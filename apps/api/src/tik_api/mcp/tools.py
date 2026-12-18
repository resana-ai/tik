"""Tik's six tools (spec §6 "MCP tools"); each mirrors a REST endpoint with the same scope and rules
and returns ids, statuses and counts, never a national code, a birth date or a photo.

- ``request_verification`` is ``outward``: an agent outside its autonomy limits gets
  ``pending_approval`` and nothing is sent. Even approved, it only sends a consent invitation; no
  check runs without the candidate's own consent.
- ``share_credential`` is ``outward`` and *always* answers ``pending_approval``: the person confirms
  the exact fields, audience and expiry with a one-time code (no autonomy setting lifts that).
- ``revoke_share`` is ``write``: it only reduces access, and is idempotent.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.db import system_session, tenant_session
from tik_api.errors import Problem
from tik_api.mcp import (
    Authority,
    ToolDeps,
    ToolError,
    arguments_of,
    authorize,
    count_call,
    gate,
    records,
)
from tik_api.mcp.actions import ACTIONS, HIDDEN, OURS, PERSON, WAITING
from tik_api.mcp.money import spoken, words
from tik_api.mcp.registry import add_actions
from tik_api.models.core import PERSONAL, PLATFORM, Check, Package, Subject, VerificationRequest
from tik_api.models.outcomes import Report
from tik_api.models.wallet import Credential, Share
from tik_api.schemas.requests import CandidateIn, CheckWish, RequestCreate
from tik_api.schemas.wallet import AudienceIn, ShareCreate
from tik_api.security import READER, RECRUITER, Principal, ensure_relation
from tik_api.services import providers, report_access, reports, requests, shares, wallet
from tik_api.services.common import audit
from tik_api.services.messaging import mask_contact
from tik_api.settings import get_settings
from tik_common.phone import normalize_phone

# name → (authority, scope); the README "API, MCP and events" table and Core's manifest come from this
CATALOG: dict[str, tuple[Authority, str]] = {
    "request_verification": (Authority.OUTWARD, "tik.requests:write"),
    "get_verification_report": (Authority.READ, "tik.reports:read"),
    "list_my_credentials": (Authority.READ, "tik.credentials:read"),
    "share_credential": (Authority.OUTWARD, "tik.shares:write"),
    "list_verification_packages": (Authority.READ, "tik.packages:read"),
    "revoke_share": (Authority.WRITE, "tik.shares:write"),
}
FIRST = tuple(CATALOG)  # the tools written in this file; the others call a page's route
CATALOG |= {action.name: (action.authority, action.scope) for action in ACTIONS}
# Resana's search over all products; records.py looks at the scope of each kind of record
CATALOG["search_records"] = (Authority.READ, "tik.requests:read")
# What an agent may hold: never a scope that still waits for the user's yes.
AGENT_SCOPES = {scope for _, scope in CATALOG.values()} - WAITING
# What an outside app may ask a person for.
OUTSIDE_SCOPES = AGENT_SCOPES - OURS


class CandidateArg(BaseModel):
    name: str = Field(min_length=2, max_length=200, description="The candidate's name as the employer knows it")
    mobile: str | None = Field(default=None, max_length=32, description="Iranian mobile, any usual format")
    email: str | None = Field(default=None, max_length=200)


class CheckArg(BaseModel):
    type: Literal["identity", "degree", "employment", "certificate", "reference"]
    count: int = Field(default=1, ge=1, le=5)
    min_referees: int = Field(default=2, ge=2, le=5)
    require_manager: bool = False


@asynccontextmanager
async def acting(
    ctx: Context, deps: ToolDeps, tool: str, *, relations: tuple[str, ...] | None
) -> AsyncIterator[tuple[Principal, AsyncSession]]:
    """Authenticate like REST, rate limit per agent run and open the caller's transaction (their
    organisation for employer tools, the whole product for a person's own wallet)."""
    principal = await authorize(ctx, deps, scope=CATALOG[tool][1], relations=relations)
    try:
        await count_call(deps, principal)
        if relations is None:
            async with system_session(deps.sessionmaker) as session:
                yield principal, session
        else:
            async with tenant_session(deps.sessionmaker, principal.org_id or "") as session:
                yield principal, session
                audit(
                    session,
                    tenant_id=principal.org_id,
                    actor=principal.sub,
                    agent=principal.agent,
                    action=f"mcp.{tool}",
                    target=tool,
                    details={"run_id": principal.run_id, "client_id": principal.client_id},
                )
    except Problem as exc:
        raise ToolError(exc.slug, exc.detail or exc.title) from exc


def register(server: MCPServer[Any], deps: ToolDeps) -> None:
    add_actions(server, deps, ACTIONS, HIDDEN, PERSON, OURS)

    @server.tool(
        name="search_records",
        description=(
            "Search background check requests (by candidate, role or reference) "
            "that this person may open. Every word of q must occur. total counts all of them; url opens the record."
        ),
    )
    async def search_records(
        ctx: Context,
        q: Annotated[str, Field(min_length=2, max_length=80)],
        limit: Annotated[int, Field(ge=1, le=20)] = 6,
    ) -> dict[str, Any]:
        return await records.search(ctx, deps, q, limit)

    @server.tool(
        name="request_verification",
        description=(
            "Ask for a package of checks (identity, degree, employment, references) for a candidate. This only sends the "
            "candidate a consent invitation: no check runs without the candidate's own consent for each check, and "
            "billing starts only when a check starts. Use list_verification_packages first for ids, prices and SLA. "
            "The candidate needs no record in Resana: when the user gave a name and an email or mobile, use them as they are. "
            "purpose is required (pre_employment, contractor_engagement or onboarding). Pass external_ref (for example "
            "the ATS candidate id) and it comes back unchanged on every event about the request."
        ),
    )
    async def request_verification(
        ctx: Context,
        candidate: CandidateArg,
        purpose: Literal["pre_employment", "contractor_engagement", "onboarding"] | None = None,
        package_id: str | None = None,
        checks: list[CheckArg] | None = None,
        role_title: str | None = None,
        external_ref: str | None = None,
        locale: Literal["fa", "en"] = "fa",
    ) -> dict[str, Any]:
        async with acting(ctx, deps, "request_verification", relations=RECRUITER) as (principal, session):
            if purpose is None:
                raise Problem(422, "purpose-required", "A purpose is required")
            if not package_id and not checks:
                raise Problem(422, "validation-error", "package_id or checks is required")
            body = RequestCreate(
                package_id=package_id,
                checks=[CheckWish(**c.model_dump()) for c in checks] if checks else None,
                purpose=purpose,
                role_title=role_title,
                candidate=CandidateIn(**candidate.model_dump(exclude_none=True)),
                external_ref=external_ref,
                locale=locale,
            )
            settings = get_settings()
            package = await session.get(Package, package_id) if package_id else None
            wishes = requests.wishes_of_package(package) if package else [w.model_dump() for w in body.checks or []]
            await providers.require_checks(session, settings, [str(w["type"]) for w in wishes])
            phone = normalize_phone(candidate.mobile) if candidate.mobile else None
            org = await deps.platform.org_profile(principal.org_id or "")
            contact = (
                mask_contact("mobile", phone) if phone else mask_contact("email", (candidate.email or "").casefold())
            )
            asked = "، ".join(str(w["type"]) for w in wishes)
            pending = await gate(
                deps,
                principal,
                authority=Authority.OUTWARD,
                action="tik.request_verification",
                arguments=arguments_of(ctx),
                summary=(
                    f"ارسال دعوت رضایت برای استعلام {candidate.name} ({contact}) از طرف {org.get('name')}: {asked}. "
                    f"برآورد هزینه {words(requests.estimate(wishes, package))}، هنگام شروع هر بررسی. "
                    "فقط دعوت‌نامه می‌رود؛ تا متقاضی اجازه ندهد چیزی بررسی نمی‌شود."
                ),
            )
            if pending is not None:
                return pending
            request = await requests.create_request(session, deps.platform, settings, principal, body)
            out = await requests.view(session, request)
            return {
                "request_id": out.id,
                "status": out.status,
                "checks": [{"id": c.id, "type": c.type, "status": c.status} for c in out.checks],
                "invite": {"expires_at": request.invite_expires_at.isoformat() if request.invite_expires_at else None},
                "price_estimate": spoken({"amount": request.price_estimate, "currency": "IRR"}),
                "external_ref": request.external_ref,
            }

    @server.tool(
        name="get_verification_report",
        description=(
            "The report of a verification request: before it is ready, the status of each check; afterwards the sections "
            "with source, method, assurance level, date and any discrepancy, for an organisation allowed to read it. A "
            "candidate gets their own copy (no referee answers). Never a national code, birth date or photo, and no "
            "overall score: the decision is a person's."
        ),
    )
    async def get_verification_report(ctx: Context, request_id: str, version: int | None = None) -> dict[str, Any]:
        principal = await authorize(ctx, deps, scope=CATALOG["get_verification_report"][1], relations=None)
        try:
            async with system_session(deps.sessionmaker) as session:
                request = await session.get(VerificationRequest, request_id)
                if request is None:
                    raise Problem(404, "not-found", "Not found")
                relation: str | None = None
                if principal.org_id and principal.org_id == request.tenant_id:
                    for candidate_relation in READER:
                        if await deps.platform.authz_check(
                            subject=principal.subject, relation=candidate_relation, object=f"org:{request.tenant_id}"
                        ):
                            relation = candidate_relation
                            break
                if relation is not None:
                    _report, view = await report_access.open_report(session, principal, relation, request, version)
                    return _plain({**view, "viewer": "organization"})
                subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
                if subject is None or request.subject_id != subject.id:
                    raise Problem(403, "forbidden", "Not allowed", required_relation="tik_report_reader")
                own_report = await session.scalar(
                    select(Report).where(Report.request_id == request.id).order_by(Report.version.desc()).limit(1)
                )
                if own_report is None:
                    checks = (await session.scalars(select(Check).where(Check.request_id == request.id))).all()
                    return {
                        "request_id": request.id,
                        "status": request.status,
                        "ready": False,
                        "checks": [{"id": c.id, "type": c.type, "status": c.status} for c in checks],
                    }
                return _plain(
                    {
                        **report_access.report_view(
                            own_report, await reports.subject_names(session, request), candidate=True
                        ),
                        "viewer": "candidate",
                    }
                )
        except Problem as exc:
            if exc.slug == "report-not-ready":
                async with system_session(deps.sessionmaker) as session:
                    request = await session.get(VerificationRequest, request_id)
                    if request is not None and (principal.org_id == request.tenant_id):
                        checks = (await session.scalars(select(Check).where(Check.request_id == request.id))).all()
                        return {
                            "request_id": request.id,
                            "status": request.status,
                            "ready": False,
                            "checks": [
                                {
                                    "id": c.id,
                                    "type": c.type,
                                    "status": c.status,
                                    "result": c.result if c.status == "completed" else None,
                                }
                                for c in checks
                            ],
                        }
            raise ToolError(exc.slug, exc.detail or exc.title) from exc

    @server.tool(
        name="list_my_credentials",
        description=(
            "The signed-in person's wallet: each credential's type, title, assurance level, issue and expiry, status and "
            "whether its tick shows on their profile. Claim values are not returned."
        ),
    )
    async def list_my_credentials(
        ctx: Context,
        type: Literal["identity", "degree", "employment", "certificate", "reference_summary"] | None = None,
        include_expired: bool = False,
    ) -> dict[str, Any]:
        async with acting(ctx, deps, "list_my_credentials", relations=None) as (principal, session):
            stmt = select(Credential).where(Credential.user_id == principal.sub).order_by(Credential.issued_at.desc())
            if type:
                stmt = stmt.where(Credential.type == type)
            items = []
            for credential in (await session.scalars(stmt)).all():
                view = wallet.view(credential)
                if view["status"] == "revoked" or (view["status"] == "expired" and not include_expired):
                    continue
                items.append(
                    {
                        k: view[k]
                        for k in (
                            "credential_id",
                            "type",
                            "title",
                            "assurance_level",
                            "issued_at",
                            "expires_at",
                            "status",
                            "visibility",
                            "environment",
                        )
                    }
                )
            return _plain({"items": items})

    @server.tool(
        name="share_credential",
        description=(
            "Prepare a selective share of the person's credentials with an organisation or a link. It ALWAYS answers "
            "pending_approval: the person confirms the exact fields, audience and expiry with a one-time code and nothing "
            "is visible before that. disclosed_fields maps each credential id to the fields to reveal (omit for the minimal "
            "default); the national code, date of birth and photo can never be disclosed. expires_in_days is 7, 30 or 90."
        ),
    )
    async def share_credential(
        ctx: Context,
        credential_ids: list[str],
        audience: AudienceIn,
        disclosed_fields: dict[str, list[str]] | None = None,
        expires_in_days: Literal[7, 30, 90] = 30,
    ) -> dict[str, Any]:
        async with acting(ctx, deps, "share_credential", relations=None) as (principal, _session):
            async with tenant_session(deps.sessionmaker, PERSONAL) as personal:
                body = ShareCreate(
                    credential_ids=credential_ids,
                    disclosed_fields=disclosed_fields or {},
                    audience=audience,
                    expires_in_days=expires_in_days,
                )
                share = await shares.create_share(
                    personal, deps.platform, get_settings(), principal, body, pending_for_agent=True
                )
                credentials = [await personal.get(Credential, c) for c in share.credential_ids]
                card = {
                    "audience": share.audience,
                    "expires_at": share.expires_at.isoformat(),
                    "share_id": share.id,
                    "fields": [
                        {
                            "credential": c.title if c else "",
                            "type": c.type if c else "",
                            "fields": share.disclosed_fields.get(c.id, []),
                        }
                        for c in credentials
                        if c
                    ],
                }
                approval_id = await deps.platform.request_approval(
                    agent=principal.agent or "agent",
                    on_behalf_of=principal.sub,
                    action="tik.share_credential",
                    summary=f"Share {sum(len(v) for v in share.disclosed_fields.values())} fields from {len(credentials)} credential(s) until {share.expires_at.date()}",
                    payload=card,
                    org_id=principal.org_id,
                )
                share.approval_id = approval_id
                settings = get_settings()
                return {
                    "status": "pending_approval",
                    "approval_id": approval_id,
                    "share_id": share.id,
                    "url": shares.share_url(settings, share.id),
                    "expires_at": share.expires_at.isoformat(),
                    "confirm_url": f"{str(settings.public_url).rstrip('/')}/wallet/shares?confirm={share.id}",
                    "needs": "the person's one-time code in Tik",
                }

    @server.tool(
        name="list_verification_packages",
        description="Packages and checks an organisation can request, with price (tell the person the words, in toman), SLA in business days and the checks each holds. Use before request_verification.",
    )
    async def list_verification_packages(
        ctx: Context, lang: Literal["fa", "en"] = "fa", include_custom: bool = True
    ) -> dict[str, Any]:
        async with acting(ctx, deps, "list_verification_packages", relations=("member",)) as (principal, session):
            tenants = [PLATFORM] + ([principal.org_id] if include_custom and principal.org_id else [])
            rows = (
                await session.scalars(
                    select(Package)
                    .where(or_(*[Package.tenant_id == t for t in tenants]), Package.status == "active")
                    .order_by(Package.price)
                )
            ).all()
            active = await providers.available_checks(session, get_settings())
            return {
                "verification_available": bool(active),
                "packages": [
                    {
                        "id": p.id,
                        "name": p.name_fa if lang == "fa" else p.name_en,
                        "checks": p.checks,
                        "price": spoken({"amount": p.price, "currency": "IRR"}),
                        "sla_days": p.sla_days,
                        "custom": p.tenant_id != PLATFORM,
                    }
                    for p in rows
                    if all(w["type"] in active for w in p.checks)
                ],
            }

    @server.tool(
        name="revoke_share",
        description="Revoke one of the person's own shares at once: the link answers 410 from then on. It only reduces access; to share again a new share is made. Safe to repeat.",
    )
    async def revoke_share(ctx: Context, share_id: str) -> dict[str, Any]:
        async with acting(ctx, deps, "revoke_share", relations=None) as (principal, _session):
            async with tenant_session(deps.sessionmaker, PERSONAL) as personal:
                share = await personal.get(Share, share_id, with_for_update=True)
                if share is None or share.user_id != principal.sub:
                    raise Problem(404, "not-found", "Not found")
                await shares.revoke_share(personal, share, "agent" if principal.is_agent else "user")
                audit(
                    personal,
                    tenant_id=PERSONAL,
                    actor=principal.sub,
                    agent=principal.agent,
                    action="mcp.revoke_share",
                    target=share.id,
                    details={"run_id": principal.run_id},
                )
                return {
                    "share_id": share.id,
                    "status": "revoked",
                    "revoked_at": share.revoked_at.isoformat() if share.revoked_at else clock.now().isoformat(),
                }


def _plain(value: Any) -> dict[str, Any]:
    """JSON-safe copy (datetimes as ISO strings) of what a service returned."""
    import json

    plain: dict[str, Any] = json.loads(
        json.dumps(value, default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o))
    )
    return plain


_ = (ensure_relation,)
