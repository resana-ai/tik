"""Provider registry and health for the ops console and the checks worker (spec §3 "providers")."""

from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.errors import Problem
from tik_api.models.core import Provider, ProviderTxn
from tik_api.services.common import audit
from tik_api.settings import Settings

BREAKER_OPEN_AFTER = 3
BREAKER_SECONDS = 60
WORKER_TTL = timedelta(seconds=120)
CHECKS = {"identity", "degree", "certificate", "reference", "employment"}
REQUIRED = {
    "identity": {"identity_match", "identity_inquiry"},
    "degree": {"degree_registry"},
    "certificate": {"certificate_verifier"},
}


async def announce(session: AsyncSession, adapters: Mapping[str, str]) -> None:
    """Only the worker receives provider credentials. Preserve staff overrides and health."""
    now = clock.now()
    for name, kind in sorted(adapters.items()):
        stmt = insert(Provider).values(id=name, kind=kind, sandbox=False, worker_seen_at=now)
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=[Provider.id],
                set_={"worker_seen_at": now},
                where=(
                    Provider.sandbox.is_(False)
                    & (Provider.kind == kind)
                    & (Provider.worker_seen_at.is_(None) | (Provider.worker_seen_at < now - timedelta(seconds=30)))
                ),
            )
        )


async def available_checks(session: AsyncSession, settings: Settings) -> set[str]:
    if settings.allow_sandbox_providers and settings.env in {"dev", "test"}:
        return CHECKS.copy()
    if not settings.verification_enabled:
        return set()
    now = clock.now()
    active = {
        p.kind
        for p in await list_all(session)
        if not p.sandbox
        and p.worker_seen_at
        and p.worker_seen_at > now - WORKER_TTL
        and p.status in {"healthy", "degraded"}
        and (p.open_until is None or p.open_until <= now)
    }
    if not active:
        return set()
    # Employment and reference workflows go to people, without an external registry.
    return {kind for kind in CHECKS if REQUIRED.get(kind, set()) <= active}


async def require_checks(session: AsyncSession, settings: Settings, kinds: list[str]) -> None:
    allowed = await available_checks(session, settings)
    if not allowed or not set(kinds) <= allowed:
        raise Problem(503, "provider-unavailable", "The verification provider is unavailable")


def view(provider: Provider) -> dict[str, Any]:
    return {
        "id": provider.id,
        "kind": provider.kind,
        "priority": provider.priority,
        "status": provider.status,
        "unit_cost": provider.unit_cost,
        "daily_quota": provider.daily_quota,
        "used_today": provider.used_today,
        "sandbox": provider.sandbox,
        "failures": provider.failures,
        "last_latency_ms": provider.last_latency_ms,
        "circuit_open": bool(provider.open_until and provider.open_until > clock.now()),
    }


async def list_all(session: AsyncSession) -> list[Provider]:
    return list((await session.scalars(select(Provider).order_by(Provider.kind, Provider.priority))).all())


async def patch(
    session: AsyncSession, settings: Settings, provider_id: str, *, priority: int | None, status: str | None, actor: str
) -> Provider:
    provider = await session.get(Provider, provider_id, with_for_update=True)
    if provider is None:
        raise Problem(404, "not-found", "Not found")
    if provider.sandbox and not settings.allow_sandbox_providers and status in {"healthy", "degraded"}:
        raise Problem(409, "sandbox-only", "A sandbox provider cannot be enabled here")
    if priority is not None:
        provider.priority = priority
    if status is not None:
        if status not in {"healthy", "degraded", "down", "disabled"}:
            raise Problem(422, "validation-error", "Unknown status")
        provider.status = status
        if status == "healthy":
            provider.failures, provider.open_until = 0, None
    audit(
        session,
        tenant_id=None,
        actor=actor,
        action="provider.patch",
        target=provider.id,
        details={"status": status, "priority": priority},
    )
    return provider


async def worker_config(session: AsyncSession, settings: Settings) -> list[dict[str, Any]]:
    rows = await list_all(session)
    return [view(p) for p in rows if p.status != "disabled" and (settings.allow_sandbox_providers or not p.sandbox)]


async def report_health(session: AsyncSession, provider_id: str, *, ok: bool, latency_ms: int, cost: int) -> Provider:
    """The worker reports each provider call: failures open the circuit, successes close it."""
    provider = await session.get(Provider, provider_id, with_for_update=True)
    if provider is None:
        raise Problem(404, "not-found", "Not found")
    now = clock.now()
    provider.last_latency_ms, provider.used_today = latency_ms, provider.used_today + 1
    if ok:
        provider.failures, provider.open_until = 0, None
        if provider.status in {"degraded", "down"}:
            provider.status = "healthy"
    else:
        provider.failures += 1
        if provider.failures >= BREAKER_OPEN_AFTER:
            provider.status = "down" if provider.failures >= 2 * BREAKER_OPEN_AFTER else "degraded"
            provider.open_until = now + timedelta(seconds=BREAKER_SECONDS * min(provider.failures, 10))
    return provider


async def healthy_for(session: AsyncSession, kind: str) -> bool:
    now = clock.now()
    rows = (
        await session.scalars(
            select(Provider).where(Provider.kind == kind, Provider.status.in_(("healthy", "degraded")))
        )
    ).all()
    return any(not p.open_until or p.open_until <= now for p in rows)


async def cost_report(session: AsyncSession, since: Any) -> list[dict[str, Any]]:
    rows = (await session.scalars(select(ProviderTxn).where(ProviderTxn.created_at >= since))).all()
    totals: dict[tuple[str, str], dict[str, int]] = {}
    for txn in rows:
        bucket = totals.setdefault((txn.provider, txn.environment), {"calls": 0, "cost": 0})
        bucket["calls"] += 1
        bucket["cost"] += txn.cost
    return [{"provider": p, "environment": env, **vals} for (p, env), vals in sorted(totals.items())]
