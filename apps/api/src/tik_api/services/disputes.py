"""Disputes and notices before a negative decision (spec §3 "report, discrepancy, dispute")."""

from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.db import SessionMaker, tenant_session
from tik_api.domain.calendar import add_business_days, business_days_between
from tik_api.domain.statuses import CheckStatus, DisputeStatus
from tik_api.domain.tokens import hash_token, new_token
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import PERSONAL, Check, Subject, VerificationRequest
from tik_api.models.outcomes import CandidateNotice, Dispute, Report
from tik_api.models.people import OpsTask
from tik_api.models.platform import UserTombstone
from tik_api.models.wallet import Credential
from tik_api.platform import Platform
from tik_api.schemas.requests import NoticeCreate
from tik_api.security import Principal
from tik_api.services import checks as check_service
from tik_api.services import lifecycle, messaging, reports, wallet
from tik_api.services.common import audit, normalize_contact, seal, unseal
from tik_api.settings import Settings

log = structlog.get_logger()
WINDOW_DAYS = 30
NOTICE_MIN_DAYS = 5


async def open_dispute(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    *,
    check_id: str,
    reason: str,
    evidence: list[str],
) -> Dispute:
    check, request, _consent = await check_service.owned_check(session, principal, check_id)
    if CheckStatus(check.status) not in {CheckStatus.COMPLETED, CheckStatus.FULFILLED_BY_CREDENTIAL}:
        raise Problem(409, "check-not-ready", "Only a completed check can be disputed")
    latest = await reports.latest_report(session, request.id)
    delivered = (latest.delivered_at or latest.created_at) if latest else check.completed_at
    now = clock.now()
    if delivered and now - delivered > timedelta(days=WINDOW_DAYS):
        raise Problem(409, "dispute-window-closed", "The dispute window has closed", days=WINDOW_DAYS)
    uploads = await check_service.link_uploads(session, principal.sub, evidence, check) if evidence else []
    dispute = Dispute(
        id=new_id("dsp"),
        tenant_id=check.tenant_id,
        check_id=check.id,
        request_id=request.id,
        subject_id=check.subject_id or "",
        reason_enc=seal(check.tenant_id, reason),
        evidence_file_ids=[u.id for u in uploads],
        status="open",
        sla_due_at=add_business_days(now, 5),
        purge_at=None,
    )
    session.add(dispute)
    lifecycle.set_check_status(check, CheckStatus.DISPUTED)
    for credential in (
        await session.scalars(
            select(Credential).where(Credential.source_check_id == check.id, Credential.status == "active")
        )
    ).all():
        await wallet.suspend_credential(session, credential)  # a disputed claim is not shown as settled
    session.add(
        check_service.new_ops_task(
            "dispute_review",
            check=check,
            tenant_id=check.tenant_id,
            dispute_id=dispute.id,
            context={"check_type": check.type},
        )
    )
    await session.flush()
    for user_id in {request.requested_by}:
        await messaging.notify_user(
            platform,
            user_id=user_id,
            kind="tik.dispute_opened",
            title_fa="به یک نتیجه اعتراض شد",
            title_en="A check was disputed",
            link=messaging.web_link(settings, f"/requests/{request.id}"),
            org_id=None if request.tenant_id == "personal" else request.tenant_id,
            key=f"dsp:{dispute.id}",
        )
    audit(session, tenant_id=check.tenant_id, actor=principal.sub, action="dispute.open", target=dispute.id)
    return dispute


async def decide(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    dispute: Dispute,
    *,
    outcome: str,
    correction: dict[str, str] | None,
    note: str | None,
    actor: str,
) -> Dispute:
    """A staff decision, already confirmed by a second person (the caller enforces two-person)."""
    check = await session.get(Check, dispute.check_id, with_for_update=True)
    request = await session.get(VerificationRequest, dispute.request_id)
    assert check is not None
    assert request is not None
    now = clock.now()
    if outcome == "upheld":
        # the candidate was right: the result is corrected
        if correction:
            for field, value in correction.items():
                await check_service.put_claim(session, check, field, verified=value)
            check.result = "verified"
        else:
            check.result = "unable_to_verify"
            check.reason_code = "no_response"
        check.explanation = None
        dispute.status, dispute.resolution = DisputeStatus.UPHELD.value, "corrected"
    else:
        dispute.status, dispute.resolution = DisputeStatus.REJECTED.value, "confirmed"
    dispute.closed_at, dispute.purge_at = now, now + timedelta(days=3 * 365)
    if note:
        dispute.resolution_note_enc = seal(dispute.tenant_id, note)
    lifecycle.set_check_status(check, CheckStatus.COMPLETED)
    for credential in (
        await session.scalars(
            select(Credential).where(Credential.source_check_id == check.id, Credential.status == "suspended")
        )
    ).all():
        if outcome == "upheld" and check.result != "verified":
            await wallet.revoke_credential(session, credential, "dispute_upheld")
        else:
            await wallet.resume_credential(session, credential)
    await reports.create_version(session, request, "dispute_resolved")
    await messaging.notify_user(
        platform,
        user_id=request.requested_by,
        kind="tik.dispute_resolved",
        title_fa="اعتراض بررسی شد",
        title_en="A dispute was resolved",
        link=messaging.web_link(settings, f"/requests/{request.id}"),
        org_id=None if request.tenant_id == "personal" else request.tenant_id,
        key=f"dspr:{dispute.id}",
    )
    audit(
        session,
        tenant_id=dispute.tenant_id,
        actor=actor,
        action="dispute.decide",
        target=dispute.id,
        details={"outcome": outcome},
    )
    return dispute


async def withdraw(session: AsyncSession, principal: Principal, dispute_id: str) -> Dispute:
    dispute = await session.get(Dispute, dispute_id, with_for_update=True)
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    if dispute is None or subject is None or dispute.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    if dispute.status not in {"open", "under_review"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    check = await session.get(Check, dispute.check_id, with_for_update=True)
    assert check is not None
    dispute.status, dispute.closed_at = "withdrawn", clock.now()
    lifecycle.set_check_status(check, CheckStatus.COMPLETED)
    # Opening the dispute temporarily suspended these cards. End only that
    # suspension. Deletion or revocation during review remains final, and
    # credential_state still evaluates the original expiry at read time.
    suspended = (
        select(Credential)
        .where(
            Credential.tenant_id == PERSONAL,
            Credential.user_id == principal.sub,
            Credential.subject_id == subject.id,
            Credential.source_check_id == check.id,
            Credential.status == "suspended",
            Credential.revoked_at.is_(None),
        )
        .with_for_update()
    )
    for credential in (await session.scalars(suspended)).all():
        await wallet.resume_credential(session, credential)
    await session.execute(
        update(OpsTask)
        .where(
            OpsTask.dispute_id == dispute.id, OpsTask.status.in_(("open", "in_progress", "awaiting_second_approval"))
        )
        .values(status="cancelled", closed_at=clock.now())
    )
    return dispute


# --- notices before a negative decision ----------------------------------------------------------


async def _notify_candidate(
    sessionmaker: SessionMaker,
    platform: Platform,
    request: VerificationRequest,
    notice: CandidateNotice,
    org_name: str,
    response_days: int,
    link: str,
) -> None:
    # The organisation owns the request, but the account used for consent lives in the personal tenant.
    # Resolve only that account for delivery. Never infer a user from the employer's contact details.
    if not request.subject_id or notice.request_id != request.id or notice.tenant_id != request.tenant_id:
        return
    async with tenant_session(sessionmaker, PERSONAL) as personal:
        recipient = await personal.scalar(
            select(Subject.user_id)
            .outerjoin(UserTombstone, UserTombstone.user_id == Subject.user_id)
            .where(Subject.tenant_id == PERSONAL, Subject.id == request.subject_id, UserTombstone.user_id.is_(None))
        )
    if recipient is None:
        return
    await messaging.notify_user(
        platform,
        user_id=recipient,
        kind="tik.notice",
        title_fa="پیام مهم: فرصت توضیح دادن",
        title_en="Important: your chance to explain",
        body_fa=f"«{org_name}» می‌گوید ممکن است به خاطر چند نتیجه تصمیم منفی بگیرد. تا {response_days} روز کاری می‌توانید توضیح بدهید.",
        body_en=f"“{org_name}” is weighing some check results. You have {response_days} business days to explain.",
        link=link,
        key=f"ntc:{notice.id}",
    )


async def send_notice(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    request: VerificationRequest,
    principal: Principal,
    body: NoticeCreate,
    org_min_days: int,
    sessionmaker: SessionMaker,
) -> CandidateNotice:
    """Tell the candidate which checks the employer is weighing and give at least five business days
    to explain (spec §3, §10); the response is attached to the next report version."""
    minimum = max(NOTICE_MIN_DAYS, org_min_days)
    if body.response_days < minimum:
        raise Problem(
            422, "notice-period-too-short", "The candidate needs at least 5 business days to respond", minimum=minimum
        )
    ids = set(body.check_ids)
    found = {
        c.id
        for c in (await session.scalars(select(Check).where(Check.request_id == request.id, Check.id.in_(ids)))).all()
    }
    if found != ids:
        raise Problem(404, "not-found", "A check was not found in this request")
    now = clock.now()
    token = new_token()
    notice = CandidateNotice(
        id=new_id("ntc"),
        tenant_id=request.tenant_id,
        request_id=request.id,
        check_ids=sorted(ids),
        sent_by=principal.sub,
        sent_at=now,
        response_due_at=add_business_days(now, body.response_days),
        status="sent",
        token_hash=hash_token(token),
    )
    session.add(notice)
    await session.flush()
    link = messaging.portal_link(settings, f"/c/{token}/notices/{notice.id}", lang=request.locale)
    org_name = (await platform.org_profile(request.tenant_id)).get("name") or request.tenant_id
    await _notify_candidate(sessionmaker, platform, request, notice, org_name, body.response_days, link)
    contact = unseal(request.tenant_id, request.candidate_contact_enc) if request.candidate_contact_enc else "{}"
    import json

    data = json.loads(contact)
    for kind in ("mobile", "email"):
        if data.get(kind):
            found_contact = normalize_contact(str(data[kind]))
            if found_contact:
                await messaging.send_to_contact(
                    platform,
                    kind=kind,
                    value=found_contact[1],
                    channel="sms" if kind == "mobile" else "email",
                    link=link,
                    lang=request.locale,
                    subject_fa="پیام مهم از تیک",
                    subject_en="Important message from Tik",
                    email_body_fa=f"«{org_name}» می‌گوید ممکن است به خاطر چند نتیجه تصمیم منفی بگیرد. قبل از آن می‌توانید توضیح بدهید.",
                    email_body_en=f"“{org_name}” is weighing some of your check results and gives you a chance to explain.",
                    org_id=None,
                    key=f"ntc:{notice.id}:{kind}",
                )
    audit(
        session,
        tenant_id=request.tenant_id,
        actor=principal.sub,
        action="notice.send",
        target=notice.id,
        details={"checks": len(ids)},
    )
    return notice


async def respond_notice(
    session: AsyncSession, principal: Principal, notice_id: str, response: str
) -> tuple[CandidateNotice, Report]:
    notice = await session.get(CandidateNotice, notice_id, with_for_update=True)
    request = await session.get(VerificationRequest, notice.request_id) if notice else None
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    if notice is None or request is None or subject is None or request.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    now = clock.now()
    if notice.status != "sent" or now > notice.response_due_at + timedelta(hours=1):
        raise Problem(409, "invalid-transition", "The window for a response has closed")
    notice.candidate_response_enc, notice.responded_at, notice.status = (
        seal(notice.tenant_id, response),
        now,
        "responded",
    )
    report = await reports.create_version(
        session,
        request,
        "candidate_response",
        notes=[{"notice_id": notice.id, "check_ids": notice.check_ids, "text": response, "at": now.isoformat()}],
    )
    return notice, report


def days_left(notice: CandidateNotice) -> int:
    return max(0, business_days_between(clock.now(), notice.response_due_at))


_ = (Any,)
