"""The candidate's side of a request: the invite, a consent for each check, revocation (spec §3, §10).

No check job exists without an active consent: the code here checks it, the database enforces it
with a foreign key and a trigger. A consent keeps a signed snapshot of the exact text version shown,
and exists in Core as a Grant so the person can also withdraw it there.
"""

import hashlib
import hmac
import json
from datetime import datetime
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain.statuses import CHECK_FINAL, CheckStatus, RequestStatus
from tik_api.domain.tokens import hash_token
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import Check, CheckConsent, CheckJob, ConsentText, Subject, VerificationRequest
from tik_api.models.outcomes import Report
from tik_api.models.people import CandidateInvite
from tik_api.models.wallet import Credential, Share
from tik_api.platform import Platform
from tik_api.security import Principal
from tik_api.services import lifecycle, messaging, providers, stepup
from tik_api.services.common import audit, consent_retention, unseal
from tik_api.services.subjects import ensure_subject
from tik_api.settings import Settings, get_settings

log = structlog.get_logger()
GRANT_PURPOSE = "tik.verification"


async def resolve_invite(
    session: AsyncSession, token: str, *, lock: bool = False
) -> tuple[CandidateInvite, VerificationRequest]:
    invite = await session.scalar(select(CandidateInvite).where(CandidateInvite.token_hash == hash_token(token)))
    if invite is None:
        raise Problem(410, "token-invalid", "Invalid or expired link")
    request = await session.get(VerificationRequest, invite.request_id, with_for_update=lock)
    if request is None or invite.status in {"expired", "declined"} or invite.expires_at < clock.now():
        raise Problem(410, "token-invalid", "Invalid or expired link")
    if RequestStatus(request.status) in {RequestStatus.CANCELLED, RequestStatus.EXPIRED}:
        raise Problem(410, "token-invalid", "Invalid or expired link")
    return invite, request


async def current_texts(session: AsyncSession, types: list[str], lang: str) -> dict[str, ConsentText]:
    """The newest effective text of each check type in the language (falls back to Persian)."""
    out: dict[str, ConsentText] = {}
    for kind in dict.fromkeys(types):
        row = None
        for candidate_lang in (lang, "fa"):
            row = await session.scalar(
                select(ConsentText)
                .where(
                    ConsentText.check_type == kind,
                    ConsentText.lang == candidate_lang,
                    ConsentText.effective_from <= clock.now(),
                )
                .order_by(ConsentText.version.desc())
                .limit(1)
            )
            if row is not None:
                break
        if row is None:
            raise Problem(500, "consent-text-missing", "No consent text for this check")
        out[kind] = row
    return out


async def decision_scope(
    session: AsyncSession, request_id: str, accepted: list[str], declined: list[str], *, lock: bool = False
) -> tuple[list[Check], list[Check]]:
    """Omitted checks remain pending. Revalidate under lock before consuming the proof."""
    ids = accepted + declined
    if not ids or len(set(ids)) != len(ids):
        raise Problem(422, "validation-error", "Choose each check at most once")
    stmt = select(Check).where(Check.request_id == request_id, Check.id.in_(ids)).order_by(Check.id)
    checks = {c.id: c for c in (await session.scalars(stmt.with_for_update() if lock else stmt)).all()}
    if len(checks) != len(ids):
        raise Problem(422, "validation-error", "Choose checks of this request")
    if any(CheckStatus(c.status) is not CheckStatus.PENDING_CONSENT for c in checks.values()):
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    return [checks[i] for i in accepted], [checks[i] for i in declined]


def consent_binding(request_id: str, checks: list[Check], texts: dict[str, ConsentText], declined: list[Check]) -> str:
    return stepup.binding(
        "consent",
        request_id,
        sorted(c.id for c in checks),
        sorted(c.id for c in declined),
        {k: [v.version, v.body_hash] for k, v in sorted(texts.items())},
    )


async def open_invite(session: AsyncSession, platform: Platform, token: str, lang: str) -> dict[str, Any]:
    invite, request = await resolve_invite(session, token)
    if invite.status == "sent":
        invite.status, invite.opened_at = "opened", clock.now()
    checks = list(
        (await session.scalars(select(Check).where(Check.request_id == request.id).order_by(Check.created_at))).all()
    )
    texts = await current_texts(session, [c.type for c in checks], lang)
    org_name = (await platform.org_profile(request.tenant_id)).get("name") or request.tenant_id
    consents = list((await session.scalars(select(CheckConsent).where(CheckConsent.request_id == request.id))).all())
    return {
        "request_id": request.id,
        "organization": {"id": request.tenant_id, "name": org_name},
        "purpose": request.purpose,
        "role_title": request.role_title,
        "status": request.status,
        "expires_at": invite.expires_at,
        "official_domain": "tik.resana.ai",
        "checks": [
            {
                "id": c.id,
                "type": c.type,
                "status": c.status,
                "params": c.params,
                "consent": {
                    "version": texts[c.type].version,
                    "lang": texts[c.type].lang,
                    "body": texts[c.type].body,
                    "hash": texts[c.type].body_hash,
                },
                "consent_id": c.consent_id,
                "revocable": bool(
                    c.consent_id and any(x.id == c.consent_id and x.revoked_at is None for x in consents)
                ),
            }
            for c in checks
        ],
        "revocation_note": {
            "fa": "آنچه کارفرما پیش‌تر دیده قابل «پس گرفتن» نیست.",
            "en": "What the employer has already seen cannot be taken back.",
        },
        "bind_hint": "consent",
    }


async def decline_invite(session: AsyncSession, token: str) -> VerificationRequest:
    invite, request = await resolve_invite(session, token, lock=True)
    if request.subject_id:
        raise Problem(409, "invalid-transition", "Use the signed-in flow for remaining checks")
    for check in (await session.scalars(select(Check).where(Check.request_id == request.id).with_for_update())).all():
        if CheckStatus(check.status) is CheckStatus.PENDING_CONSENT:
            lifecycle.set_check_status(check, CheckStatus.DECLINED)
    invite.status = "declined"
    await lifecycle.recompute_request(session, request)
    return request


def sign_snapshot(snapshot: dict[str, Any]) -> str:
    raw = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hmac.new(get_settings().secret_bytes, raw, hashlib.sha256).hexdigest()


def snapshot_valid(consent: CheckConsent) -> bool:
    return hmac.compare_digest(sign_snapshot(consent.snapshot), consent.snapshot_sig)


async def decline_checks(
    session: AsyncSession, platform: Platform, principal: Principal, token: str, ids: list[str]
) -> VerificationRequest:
    """Decline a subset without granting access to any results or invalidating other checks."""
    _, request = await resolve_invite(session, token, lock=True)
    _, checks = await decision_scope(session, request.id, [], ids, lock=True)
    await stepup.require(platform, principal, purpose="consent", bound_to=consent_binding(request.id, [], {}, checks))
    if not principal.is_human:
        raise Problem(403, "human-action-required", "A person must do this", requires_human=True)
    if request.subject_id:
        subject = await session.get(Subject, request.subject_id)
        if not subject or subject.user_id != principal.sub:
            raise Problem(410, "token-invalid", "Invalid or expired link")
    for check in checks:
        lifecycle.set_check_status(check, CheckStatus.DECLINED)
    await lifecycle.recompute_request(session, request)
    audit(
        session,
        tenant_id=request.tenant_id,
        actor=principal.sub,
        agent=principal.agent,
        action="consent.decline",
        target=request.id,
        details={"decline_check_ids": sorted(ids)},
    )
    return request


async def grant_consent(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    *,
    invite_token: str,
    check_ids: list[str],
    decline_check_ids: list[str],
    lang: str,
    device_hmac: str | None,
) -> CheckConsent:
    """Record the consent to the chosen checks (and the declined ones); runs in a system session."""
    invite, request = await resolve_invite(session, token=invite_token, lock=True)
    if not check_ids:
        raise Problem(422, "validation-error", "Choose checks of this request to consent to")
    chosen, declined = await decision_scope(session, request.id, check_ids, decline_check_ids, lock=True)
    await providers.require_checks(session, settings, [c.type for c in chosen])
    texts = await current_texts(session, [c.type for c in chosen], lang)
    await stepup.require(
        platform, principal, purpose="consent", bound_to=consent_binding(request.id, chosen, texts, declined)
    )
    if not principal.is_human:
        raise Problem(403, "human-action-required", "A person must do this", requires_human=True)
    subject = await ensure_subject(session, principal.sub)
    if request.subject_id and request.subject_id != subject.id:
        raise Problem(410, "token-invalid", "Invalid or expired link")  # the link belongs to someone else
    request.subject_id = subject.id
    now = clock.now()
    org = await platform.org_profile(request.tenant_id)
    snapshot: dict[str, Any] = {
        "request_id": request.id,
        "organization": {"id": request.tenant_id, "name": org.get("name")},
        "subject_id": subject.id,
        "checks": [{"id": c.id, "type": c.type} for c in chosen],
        "declined_checks": [{"id": c.id, "type": c.type} for c in declined],
        "texts": {k: {"version": v.version, "lang": v.lang, "hash": v.body_hash} for k, v in texts.items()},
        "granted_at": now.isoformat(),
        "otp_proof": hashlib.sha256((principal.step_up or "").encode()).hexdigest()[:24],
        "device": device_hmac,
    }
    consent = CheckConsent(
        id=new_id("cns"),
        tenant_id=request.tenant_id,
        request_id=request.id,
        subject_id=subject.id,
        check_ids=[c.id for c in chosen],
        consent_text_versions=snapshot["texts"],
        snapshot=snapshot,
        snapshot_sig=sign_snapshot(snapshot),
        granted_at=now,
        retention_until=consent_retention(now),
    )
    try:
        consent.core_grant_id = await platform.create_grant(
            idempotency_key=f"tik-consent:{consent.id}",
            user_id=principal.sub,
            org_id=request.tenant_id,
            purpose=GRANT_PURPOSE,
            resource=f"org:{request.tenant_id}",
            scope=sorted({c.type for c in chosen}),
        )
    except Problem:
        log.warning("grant_deferred", request_id=request.id)  # the consent stands; the job retries the grant
    session.add(consent)
    await session.flush()
    for check in chosen:
        lifecycle.set_check_status(check, CheckStatus.CONSENTED, subject_id=subject.id, consent_id=consent.id)
        lifecycle.set_check_status(check, CheckStatus.AWAITING_INPUT)
    for check in declined:
        if CheckStatus(check.status) is CheckStatus.PENDING_CONSENT:
            lifecycle.set_check_status(check, CheckStatus.DECLINED)
    invite.status = "accepted"
    await lifecycle.recompute_request(session, request)
    await _after_status(session, platform, settings, request, f"{len(chosen)}")
    audit(
        session,
        tenant_id=request.tenant_id,
        actor=principal.sub,
        agent=principal.agent,
        action="consent.grant",
        target=consent.id,
        details={"checks": len(chosen), "declined": len(declined)},
    )
    return consent


async def _after_status(
    session: AsyncSession, platform: Platform, settings: Settings, request: VerificationRequest, detail: str
) -> None:
    await messaging.notify_user(
        platform,
        user_id=request.requested_by,
        kind="tik.consent",
        title_fa="متقاضی جواب داد",
        title_en="The candidate answered",
        body_fa="تصمیم او را در صفحه‌ی درخواست ببینید.",
        body_en="See the decision on the request page.",
        link=messaging.web_link(settings, f"/requests/{request.id}"),
        org_id=request.tenant_id,
        key=f"consent:{request.id}:{detail}",
    )


async def apply_revocation(session: AsyncSession, platform: Platform | None, consent: CheckConsent, *, by: str) -> bool:
    """Revoke a consent now and in the same transaction: stop its checks and jobs, revoke the
    credentials derived from them and the shares of those, cut the employer's access. Idempotent."""
    if consent.revoked_at is not None:
        return False
    now = clock.now()
    consent.revoked_at, consent.revoked_by = now, by
    request = await session.get(VerificationRequest, consent.request_id)
    await session.execute(
        update(CheckJob)
        .where(CheckJob.consent_id == consent.id, CheckJob.status.in_(("queued", "locked")))
        .values(status="cancelled")
    )
    for check in (await session.scalars(select(Check).where(Check.id.in_(consent.check_ids)).with_for_update())).all():
        if CheckStatus(check.status) not in CHECK_FINAL | {CheckStatus.DISPUTED}:
            await lifecycle.cancel_check_work(session, check)
        await _revoke_derived(session, check, "consent_withdrawn")
    if request is not None:
        await lifecycle.recompute_request(session, request)
        # the report loses the sections of withdrawn checks and its PDF is no longer served
        for report in (await session.scalars(select(Report).where(Report.request_id == request.id))).all():
            report.file_key = None
    if consent.core_grant_id and platform is not None and by != "core":
        try:
            await platform.revoke_grant(consent.core_grant_id)
        except Problem:
            consent.grant_revoke_pending = True  # the job retries; Tik's own record already stops the work
    audit(session, tenant_id=consent.tenant_id, actor=by, action="consent.revoke", target=consent.id)
    return True


async def _revoke_derived(session: AsyncSession, check: Check, reason: str) -> None:
    from tik_api.services import shares, wallet

    for ref in check.evidence_refs:  # a credential shared in place of a check: the share ends, not the credential
        if ref.startswith("shr_"):
            share = await session.get(Share, ref)
            if share is not None:
                await shares.revoke_share(session, share, reason)

    for credential in (
        await session.scalars(
            select(Credential).where(Credential.source_check_id == check.id, Credential.status != "revoked")
        )
    ).all():
        await wallet.revoke_credential(session, credential, reason)


async def revoke_consent(
    session: AsyncSession, platform: Platform, principal: Principal, consent_id: str
) -> CheckConsent:
    consent = await session.get(CheckConsent, consent_id, with_for_update=True)
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    if consent is None or subject is None or consent.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    await stepup.require(
        platform, principal, purpose="consent_revoke", bound_to=stepup.binding("consent_revoke", consent.id)
    )
    await apply_revocation(session, platform, consent, by="subject")
    return consent


async def revoke_by_grant(session: AsyncSession, grant_id: str) -> int:
    """``core.consent.revoked``: the person withdrew the grant in Core."""
    rows = (
        await session.scalars(select(CheckConsent).where(CheckConsent.core_grant_id == grant_id).with_for_update())
    ).all()
    changed = 0
    for consent in rows:
        changed += await apply_revocation(session, None, consent, by="core")
    return changed


def shares_of(credential_ids: list[str]) -> Any:
    return select(Share).where(Share.credential_ids.overlap(credential_ids))  # pragma: no cover


_ = (unseal, datetime)
