"""Helpers every service uses: encryption, keyed hashes, events and audit records."""

from datetime import datetime
from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain.tokens import keyed_hash
from tik_api.errors import Problem
from tik_api.events import outbox
from tik_api.settings import Settings, get_settings
from tik_common.crypto import FieldCipher
from tik_common.phone import normalize_phone

CONSENT_KEPT_YEARS = 5


def consent_retention(granted: datetime) -> datetime:
    """How long a consent record is kept. A consent of 29 February ends on 28 February."""
    year = granted.year + CONSENT_KEPT_YEARS
    try:
        return granted.replace(year=year)
    except ValueError:
        return granted.replace(year=year, day=28)


T = TypeVar("T")


def cipher() -> FieldCipher:
    return FieldCipher(get_settings().secret_bytes)


def seal(tenant_id: str, value: str) -> str:
    return cipher().encrypt(tenant_id, value)


def unseal(tenant_id: str, token: str) -> str:
    return cipher().decrypt(tenant_id, token)


def hmac_of(kind: str, value: str, settings: Settings | None = None) -> str:
    """Keyed hash of a national code, contact or device, namespaced by ``kind``."""
    return keyed_hash((settings or get_settings()).secret_bytes, f"{kind}:{value}")


def normalize_contact(raw: str) -> tuple[str, str] | None:
    """``(kind, value)`` where kind is ``mobile`` (E.164) or ``email`` (lower-cased), else ``None``."""
    text = raw.strip()
    if "@" in text:
        local, _, domain = text.rpartition("@")
        if local and "." in domain and " " not in text:
            return "email", f"{local}@{domain}".casefold()
        return None
    phone = normalize_phone(text)
    return ("mobile", phone) if phone else None


def contact_hmac(raw: str) -> str | None:
    found = normalize_contact(raw)
    return hmac_of(found[0], found[1]) if found else None


def default_channel(kind: str) -> str:
    return "sms" if kind == "mobile" else "email"


async def get_or_404(session: AsyncSession, model: type[T], ident: str, what: str = "Not found") -> T:
    row = await session.get(model, ident)
    if row is None:
        raise Problem(404, "not-found", what)
    return row


async def lock_or_404(session: AsyncSession, model: type[T], ident: str, what: str = "Not found") -> T:
    row = await session.get(model, ident, with_for_update=True)
    if row is None:
        raise Problem(404, "not-found", what)
    return row


def emit(session: AsyncSession, type: str, subject: str, data: dict[str, Any], tenant_id: str | None) -> None:
    # an event about a person's own wallet belongs to no organisation: Core's contract still wants a tenant
    outbox.emit(session, type=type, subject=subject, data=data, tenant_id=tenant_id or "personal")


def audit(
    session: AsyncSession,
    *,
    tenant_id: str | None,
    actor: str,
    action: str,
    target: str,
    agent: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Tamper-evident record in Core ``audit``; ``details`` holds no personal data."""
    outbox.audit(session, tenant_id=tenant_id, actor=actor, action=action, target=target, agent=agent, details=details)


async def first[M](session: AsyncSession, stmt: Any) -> M | None:
    return (await session.scalars(stmt.limit(1))).first()


def jalali_month(at: datetime) -> str:
    from tik_common.jalali import to_jalali

    j = to_jalali(at.date())
    return f"{j.year:04d}-{j.month:02d}"


def now() -> datetime:
    return clock.now()


__all__ = [
    "audit", "cipher", "contact_hmac", "default_channel", "emit", "first", "get_or_404", "hmac_of",
    "jalali_month", "lock_or_404", "normalize_contact", "now", "seal", "select", "unseal",
]  # fmt: skip
