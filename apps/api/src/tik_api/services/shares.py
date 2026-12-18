"""Selective sharing of credentials: create, confirm, present, revoke (spec §3 "share", §6)."""

from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import disclosure
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import PERSONAL
from tik_api.models.wallet import Credential, Share, ShareView, UserSettings
from tik_api.platform import Platform
from tik_api.schemas.wallet import ShareCreate, ShareOut
from tik_api.security import Principal
from tik_api.services import issuer, messaging, stepup, wallet
from tik_api.services.common import audit
from tik_api.settings import Settings
from tik_common.vc import sdjwt

log = structlog.get_logger()
VIEW_RETENTION_DAYS = 90


async def user_settings(session: AsyncSession, user_id: str) -> UserSettings:
    row = await session.get(UserSettings, user_id)
    if row is None:
        row = UserSettings(user_id=user_id, tenant_id=PERSONAL)
        session.add(row)
        await session.flush()
    return row


def share_binding(
    credential_ids: list[str],
    fields: dict[str, list[str]],
    audience: dict[str, Any],
    expires_in_days: int,
    *,
    for_check: str | None = None,
) -> str:
    selection = stepup.binding(
        "share", sorted(credential_ids), {k: sorted(v) for k, v in sorted(fields.items())}, audience, expires_in_days
    )
    return stepup.binding("share", "reuse", for_check, selection) if for_check else selection


def share_state(share: Share, now: Any = None) -> str:
    moment = now or clock.now()
    if share.revoked_at is not None:
        return "revoked"
    if share.expires_at <= moment:
        return "expired"
    return "pending_confirmation" if share.state == "pending_confirmation" else "active"


def share_url(settings: Settings, share_id: str) -> str:
    return messaging.web_link(settings, f"/v/{share_id}")


def share_view(share: Share, settings: Settings) -> ShareOut:
    return ShareOut(
        id=share.id,
        url=share_url(settings, share.id),
        status=share_state(share),
        expires_at=share.expires_at,
        disclosed_field_count=sum(len(v) for v in share.disclosed_fields.values()),
        credential_ids=share.credential_ids,
        disclosed_fields=share.disclosed_fields,
        audience=share.audience,
        view_count=share.view_count,
        approval_id=share.approval_id,
        created_at=share.created_at,
    )


async def resolve_selection(
    session: AsyncSession, user_id: str, body: ShareCreate
) -> tuple[list[Credential], dict[str, list[str]]]:
    credentials: list[Credential] = []
    for credential_id in dict.fromkeys(body.credential_ids):
        credential = await session.get(Credential, credential_id)
        if credential is None or credential.user_id != user_id:
            raise Problem(404, "not-found", "Not found")
        state = wallet.credential_state(credential)
        if state != "active":
            raise Problem(
                410, "share-unavailable", "This share is expired or revoked", credential_id=credential_id, state=state
            )
        credentials.append(credential)
    fields: dict[str, list[str]] = {}
    refused: list[str] = []
    for credential in credentials:
        requested = body.disclosed_fields.get(credential.id)
        if requested is None:
            fields[credential.id] = disclosure.minimal_fields(credential.type)
            continue
        refused += [f for f in requested if disclosure.is_never_disclosable(f)]
        allowed, unknown = disclosure.split_fields(
            credential.type, [f for f in requested if not disclosure.is_never_disclosable(f)]
        )
        refused += unknown
        fields[credential.id] = allowed
    unknown_ids = set(body.disclosed_fields) - {c.id for c in credentials}
    if unknown_ids:
        raise Problem(422, "validation-error", "disclosed_fields names a credential that is not in the share")
    if refused:
        raise Problem(422, "field-not-disclosable", "This field cannot be disclosed", fields=sorted(set(refused)))
    if any(not v for v in fields.values()):
        raise Problem(422, "validation-error", "Choose at least one field of each credential")
    return credentials, fields


async def create_share(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    body: ShareCreate,
    *,
    pending_for_agent: bool = False,
    for_check: str | None = None,
) -> Share:
    prefs = await user_settings(session, principal.sub)
    options = wallet.expiry_options(prefs.plan)
    days = body.expires_in_days or prefs.default_share_expiry_days
    if days not in options:
        raise Problem(
            422,
            "expiry-too-long" if days > max(options) else "validation-error",
            "The expiry is not allowed in your plan",
            allowed=list(options),
        )
    credentials, fields = await resolve_selection(session, principal.sub, body)
    audience = body.audience.model_dump(exclude_none=True)
    if audience["type"] == "org" and not audience.get("org_id"):
        raise Problem(422, "validation-error", "audience.org_id is required for an organisation")
    if prefs.plan != "plus" and await wallet.active_shares_count(session, principal.sub) >= 3 and not pending_for_agent:
        raise Problem(409, "share-limit", "Concurrent share limit reached", limit=3)
    bound = share_binding([c.id for c in credentials], fields, audience, days, for_check=for_check)
    if not pending_for_agent:
        await stepup.require(platform, principal, purpose="share", bound_to=bound)
        if not principal.is_human:
            raise Problem(403, "human-action-required", "A person must do this", requires_human=True)
    now = clock.now()
    share = Share(
        id=new_id("shr"),
        tenant_id=PERSONAL,
        user_id=principal.sub,
        credential_ids=[c.id for c in credentials],
        disclosed_fields=fields,
        audience=audience,
        expires_at=now + timedelta(days=days),
        state="pending_confirmation" if pending_for_agent else "active",
        confirmed_at=None if pending_for_agent else now,
        created_by_agent=principal.agent,
        purge_at=now + timedelta(days=days + VIEW_RETENTION_DAYS),
    )
    session.add(share)
    await session.flush()
    audit(
        session,
        tenant_id=PERSONAL,
        actor=principal.sub,
        agent=principal.agent,
        action="share.create",
        target=share.id,
        details={"credentials": len(credentials), "audience": audience["type"]},
    )
    return share


async def confirm_share(session: AsyncSession, platform: Platform, principal: Principal, share_id: str) -> Share:
    """The person approves a share an agent prepared: with a fresh code bound to its exact contents."""
    share = await session.get(Share, share_id, with_for_update=True)
    if share is None or share.user_id != principal.sub:
        raise Problem(404, "not-found", "Not found")
    if share_state(share) in {"revoked", "expired"}:
        raise Problem(410, "share-unavailable", "This share is expired or revoked")
    if share.state == "pending_confirmation":
        days = max(1, round((share.expires_at - (share.created_at or clock.now())).total_seconds() / 86400))
        bound = share_binding(share.credential_ids, share.disclosed_fields, share.audience, days)
        await stepup.require(platform, principal, purpose="share", bound_to=bound)
        if not principal.is_human:
            raise Problem(403, "human-action-required", "A person must do this", requires_human=True)
        share.state, share.confirmed_at = "active", clock.now()
        if share.approval_id:
            try:
                await platform.decide_approval(
                    approval_id=share.approval_id, decision="approve", note="confirmed with a one-time code in Tik"
                )
            except Problem:
                log.warning("approval_not_recorded", share_id=share.id)
        audit(session, tenant_id=PERSONAL, actor=principal.sub, action="share.confirm", target=share.id)
    return share


async def revoke_share(session: AsyncSession, share: Share, reason: str = "user") -> Share:
    """Immediate and idempotent: the link answers 410 from the next request (spec §3)."""
    if share.revoked_at is None:
        share.revoked_at, share.revoke_reason = clock.now(), reason
        audit(session, tenant_id=PERSONAL, actor=share.user_id, action="share.revoke", target=share.id)
    return share


async def present(session: AsyncSession, settings: Settings, share: Share, *, viewer_org: str | None) -> dict[str, Any]:
    """What a verifier sees: only the disclosed claims, signature and status checked; counted once."""
    if share_state(share) != "active":
        raise Problem(410, "share-unavailable", "This share is expired or revoked")
    if share.audience.get("type") == "org" and viewer_org != share.audience.get("org_id"):
        raise Problem(403, "forbidden", "This share is for another organisation")
    keys = await issuer.trusted_keys(session)
    items: list[dict[str, Any]] = []
    for credential_id in share.credential_ids:
        credential = await session.get(Credential, credential_id)
        if credential is None or credential.status == "revoked":
            raise Problem(410, "share-unavailable", "This share is expired or revoked")
        issued = await wallet.load_disclosures(credential)
        compact = sdjwt.present(issued, share.disclosed_fields.get(credential_id, []))
        state = wallet.credential_state(credential)
        try:
            checked = sdjwt.verify(compact, keys, check_time=False)
            signature, claims = (
                True,
                {k: v for k, v in checked.claims.items() if k in share.disclosed_fields.get(credential_id, [])},
            )
        except sdjwt.SdJwtError:
            signature, claims = False, {}
        items.append(
            {
                "id": credential.id,
                "type": credential.type,
                "title": credential.title,
                "assurance_level": credential.assurance_level,
                "environment": credential.environment,
                "issued_at": credential.issued_at,
                "expires_at": credential.expires_at,
                "status": state,
                "claims": claims,
                "sd_jwt": compact,
                "format": "dc+sd-jwt",
                "checks": {
                    "signature": signature,
                    "revoked": False,
                    "suspended": state == "suspended",
                    "expired": state == "expired",
                },
            }
        )
    share.view_count += 1
    session.add(
        ShareView(
            id=new_id("viw"),
            tenant_id=PERSONAL,
            share_id=share.id,
            viewer_kind="org" if viewer_org else "link",
            org_id=viewer_org,
            purge_at=share.expires_at + timedelta(days=VIEW_RETENTION_DAYS),
        )
    )
    return {
        "share": {"id": share.id, "expires_at": share.expires_at, "audience": share.audience.get("type", "link")},
        "issuer": {"did": settings.issuer_did, "name": "Tik — Resana AI"},
        "credentials": items,
        "sandbox": any(i["environment"] == "sandbox" for i in items),
    }
