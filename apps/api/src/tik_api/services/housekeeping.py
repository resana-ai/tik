"""Everything the scheduled jobs do (spec §4 "background and scheduled jobs"). Each function takes one
transaction, is idempotent (a rerun after a crash changes nothing twice) and returns counts."""

from collections.abc import Awaitable, Callable, Sequence
from datetime import timedelta
from typing import Any, cast

import structlog
from sqlalchemy import CursorResult, Delete, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain.calendar import add_business_days, business_days_between
from tik_api.domain.statuses import CHECK_FINAL, CheckStatus, RequestStatus
from tik_api.domain.tokens import hash_token, new_token
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import Check, CheckConsent, CheckJob, Claim, Subject, Upload, VerificationRequest
from tik_api.models.outcomes import CandidateNotice, Dispute, Report
from tik_api.models.people import CandidateInvite, EmploymentConfirmation, OpsTask, Referee, ReferenceResponse
from tik_api.models.wallet import Credential, Share, ShareView, StatusList
from tik_api.platform import Platform
from tik_api.services import checks as check_service
from tik_api.services import consents, lifecycle, messaging, providers, references
from tik_api.services.common import audit, unseal
from tik_api.settings import Settings

log = structlog.get_logger()
PROVIDER_FALLBACK_AFTER = timedelta(hours=72)


async def _deleted(session: AsyncSession, statement: Delete) -> int:
    """Rows a DELETE removed."""
    result = cast(CursorResult[Any], await session.execute(statement))
    return int(result.rowcount or 0)


async def expire_links(session: AsyncSession, platform: Platform, settings: Settings) -> dict[str, int]:
    """Invites, referee links and HR forms older than seven days; a request nobody consented to
    becomes ``expired`` and costs nothing, because usage is metered only when a check starts."""
    from tik_api.services.results import complete_check

    now = clock.now()
    counts = {"invites": 0, "requests": 0, "referees": 0, "confirmations": 0, "notices": 0, "reference_checks": 0}
    for invite in (
        await session.scalars(
            select(CandidateInvite).where(
                CandidateInvite.status.in_(("sent", "opened")), CandidateInvite.expires_at < now
            )
        )
    ).all():
        invite.status = "expired"
        counts["invites"] += 1
        request = await session.get(VerificationRequest, invite.request_id, with_for_update=True)
        if request is None or RequestStatus(request.status) is not RequestStatus.AWAITING_CONSENT:
            continue
        live = await session.scalar(
            select(func.count())
            .select_from(CandidateInvite)
            .where(CandidateInvite.request_id == request.id, CandidateInvite.status.in_(("sent", "opened")))
        )
        if live:
            continue
        for check in (
            await session.scalars(
                select(Check).where(Check.request_id == request.id, Check.status == "pending_consent").with_for_update()
            )
        ).all():
            lifecycle.set_check_status(check, CheckStatus.EXPIRED)
        await lifecycle.recompute_request(session, request)
        counts["requests"] += 1
    for referee in (
        await session.scalars(
            select(Referee).where(
                Referee.status.in_(("invited", "opened", "consented")), Referee.token_expires_at < now
            )
        )
    ).all():
        referee.status, referee.token_hash, referee.contact_purge_at = "expired", None, now
        counts["referees"] += 1
    await session.flush()
    for check in (
        await session.scalars(
            select(Check).where(Check.type == "reference", Check.status == "in_progress").with_for_update()
        )
    ).all():
        request = await session.get(VerificationRequest, check.request_id)
        if request is not None and await references.maybe_close(session, platform, check, request, now=now):
            counts["reference_checks"] += 1
    for row in (
        await session.scalars(
            select(EmploymentConfirmation).where(
                EmploymentConfirmation.status.in_(("sent", "opened")), EmploymentConfirmation.expires_at < now
            )
        )
    ).all():
        row.status = "expired"
        counts["confirmations"] += 1
        held = await session.get(Check, row.check_id, with_for_update=True)
        request = await session.get(VerificationRequest, held.request_id) if held else None
        if held is None or request is None or held.status != "in_progress":
            continue
        attempts = int(held.params.get("hr_attempts", 0)) + 1
        held.params = {**held.params, "hr_attempts": attempts}
        if attempts >= 2:  # a second silence: neutral, not negative
            await complete_check(
                session,
                platform,
                held,
                request,
                result="unable_to_verify",
                method="employer_confirmation",
                assurance="self_declared",
                source="hr",
                reason_code="no_response",
                environment="sandbox" if request.test_mode else "production",
            )
        else:
            lifecycle.set_check_status(held, CheckStatus.MANUAL_REVIEW)
            session.add(
                check_service.new_ops_task(
                    "hr_contact_discovery", check=held, tenant_id=held.tenant_id, context={"reason": "no_response"}
                )
            )
    for notice in (
        await session.scalars(
            select(CandidateNotice).where(CandidateNotice.status == "sent", CandidateNotice.response_due_at < now)
        )
    ).all():
        notice.status = "lapsed"
        counts["notices"] += 1
    return counts


async def _each[Row: (CandidateInvite, Referee, EmploymentConfirmation)](
    session: AsyncSession, rows: Sequence[Row], remind: Callable[[Row], Awaitable[bool]]
) -> int:
    """One person at a time: a row that fails is logged and undone alone, so the links already sent to
    the others stay valid."""
    done = 0
    for row in rows:
        row_id = row.id
        try:
            async with session.begin_nested():
                done += await remind(row)
        except Exception:
            log.exception("reminder_failed", id=row_id)
    return done


async def send_reminders(session: AsyncSession, platform: Platform, settings: Settings) -> dict[str, int]:
    """Reminders at 24 and 72 hours (candidates, referees), 48 and 96 hours (HR); a fresh link each
    time, because only a hash of the old one is stored. The old link is replaced only when Core took
    the message: otherwise the person would be left without any link, and the next run tries again.
    University follow-up lives with the ops tasks."""
    now = clock.now()

    def early(row: CandidateInvite | Referee | EmploymentConfirmation, first: int, second: int) -> bool:
        if row.reminders_sent == 0:
            return now < row.created_at + timedelta(hours=first)
        # One late reminder covers both deadlines. A catch-up send would invalidate its link.
        due = row.created_at + timedelta(hours=second)
        return now < due or (row.last_sent_at is not None and row.last_sent_at >= due)

    def reminded(row: CandidateInvite | Referee | EmploymentConfirmation, token: str, sent: str | None) -> bool:
        if sent is None:
            return False
        row.token_hash, row.reminders_sent, row.last_sent_at = hash_token(token), row.reminders_sent + 1, now
        return True

    async def authorised(row: Referee | EmploymentConfirmation) -> tuple[Check, VerificationRequest] | None:
        # Token validity alone cannot authorise a follow-up. Revoking a grant
        # stops the check even if its previous contact form has not yet expired.
        # Defer to a concurrent consent decision or another reminder run.
        statement = (
            select(Check, VerificationRequest, CheckConsent)
            .join_from(Check, VerificationRequest, VerificationRequest.id == Check.request_id)
            .join_from(Check, CheckConsent, CheckConsent.id == Check.consent_id)
            .where(
                Check.id == row.check_id,
                Check.tenant_id == row.tenant_id,
                Check.type == ("reference" if isinstance(row, Referee) else "employment"),
                Check.status.in_(("awaiting_input", "in_progress")),
                VerificationRequest.tenant_id == row.tenant_id,
                VerificationRequest.status == "in_progress",
                CheckConsent.tenant_id == row.tenant_id,
                CheckConsent.request_id == Check.request_id,
                CheckConsent.subject_id == Check.subject_id,
                CheckConsent.revoked_at.is_(None),
            )
            .with_for_update(skip_locked=True)
        )
        match = (await session.execute(statement)).one_or_none()
        if match is None:
            return None
        check, request, consent = match
        if check.id not in consent.check_ids or (isinstance(row, Referee) and row.request_id != request.id):
            return None
        return check, request

    async def candidate(invite: CandidateInvite) -> bool:
        if early(invite, 24, 72):
            return False
        request = await session.get(VerificationRequest, invite.request_id)
        if request is None or RequestStatus(request.status) is not RequestStatus.AWAITING_CONSENT:
            return False
        token = new_token()
        value = unseal(invite.tenant_id, invite.contact_enc)
        sent = await messaging.send_to_contact(
            platform,
            kind="email" if "@" in value else "mobile",
            value=value,
            channel=invite.channel,
            link=messaging.portal_link(settings, f"/c/{token}", lang=request.locale),
            lang=request.locale,
            subject_fa="یادآوری: یک درخواست بررسی منتظر اجازه‌ی شماست",
            subject_en="Reminder: a verification request awaits your consent",
            email_body_fa="درخواست بررسی هنوز منتظر تصمیم شماست. تا اجازه ندهید چیزی بررسی نمی‌شود.",
            email_body_en="A verification request still awaits your decision. No check runs without your consent.",
            org_id=None,
            key=f"invite:{invite.id}:r{invite.reminders_sent + 1}:{hash_token(token)[:12]}",
        )
        return reminded(invite, token, sent)

    async def reference(referee: Referee) -> bool:
        if early(referee, 24, 72) or not referee.contact_enc:
            return False
        pair = await authorised(referee)
        if pair is None:
            return False
        _, request = pair
        token = new_token()
        value = unseal(referee.tenant_id, referee.contact_enc)
        org_name = (
            None if request.tenant_id == "personal" else (await platform.org_profile(request.tenant_id)).get("name")
        )
        sent = await references.send_invite(
            platform, settings, referee, "email" if "@" in value else "mobile", value, token, request, org_name
        )
        return reminded(referee, token, sent)

    async def employer(row: EmploymentConfirmation) -> bool:
        if early(row, 48, 96):
            return False
        pair = await authorised(row)
        if pair is None:
            return False
        check, request = pair
        token = new_token()
        claims = await check_service.read_claims(session, check)
        sent = await messaging.send_to_contact(
            platform,
            kind="email",
            value=unseal(row.tenant_id, row.contact_enc),
            channel="email",
            link=messaging.portal_link(settings, f"/e/{token}", lang=request.locale),
            lang=request.locale,
            subject_fa="یادآوری: تأیید سابقه‌ی همکاری",
            subject_en="Reminder: confirm a work record",
            email_body_fa=f"هنوز منتظر تأیید سابقه‌ی همکاری «{request.candidate_name or ''}» با «{claims.get('employer', '')}» هستیم؛ یک دقیقه وقت می‌برد.",
            email_body_en=f"We still await the confirmation of a work record at “{claims.get('employer', '')}”; it takes a minute.",
            org_id=None,
            key=f"emc:{row.id}:r{row.reminders_sent + 1}:{hash_token(token)[:12]}",
        )
        return reminded(row, token, sent)

    invites = await session.scalars(
        select(CandidateInvite)
        .where(
            CandidateInvite.status.in_(("sent", "opened")),
            CandidateInvite.reminders_sent < 2,
            CandidateInvite.expires_at > now,
            CandidateInvite.created_at <= now - timedelta(hours=24),
        )
        .with_for_update(skip_locked=True)
    )
    counts = {"candidates": await _each(session, invites.all(), candidate)}
    referees = await session.scalars(
        select(Referee)
        .where(
            Referee.status.in_(("invited", "opened")),
            Referee.reminders_sent < 2,
            Referee.token_expires_at > now,
            Referee.created_at <= now - timedelta(hours=24),
        )
        .with_for_update(skip_locked=True)
    )
    counts["referees"] = await _each(session, referees.all(), reference)
    forms = await session.scalars(
        select(EmploymentConfirmation)
        .where(
            EmploymentConfirmation.status.in_(("sent", "opened")),
            EmploymentConfirmation.reminders_sent < 2,
            EmploymentConfirmation.expires_at > now,
            EmploymentConfirmation.created_at <= now - timedelta(hours=48),
        )
        .with_for_update(skip_locked=True)
    )
    counts["hr"] = await _each(session, forms.all(), employer)
    counts["university"] = await university_followup(session, platform)
    return counts


async def university_followup(session: AsyncSession, platform: Platform) -> int:
    """Business days 7 and 14: a reminder on the ops task; day 20: ``unable_to_verify`` with an explanation."""
    from tik_api.services.results import complete_check

    now = clock.now()
    done = 0
    for task in (
        await session.scalars(
            select(OpsTask).where(
                OpsTask.kind == "degree_inquiry",
                OpsTask.status.in_(("open", "in_progress", "awaiting_second_approval")),
            )
        )
    ).all():
        elapsed = business_days_between(task.created_at, now)
        for day in (7, 14):
            if elapsed >= day and day not in task.reminded_days:
                task.reminded_days = [*task.reminded_days, day]
                task.priority = max(1, task.priority - 1)
                done += 1
        if elapsed >= 20:
            check = await session.get(Check, task.check_id or "", with_for_update=True)
            request = await session.get(VerificationRequest, check.request_id) if check else None
            task.status, task.closed_at = "cancelled", now
            if check is not None and request is not None and check.status == "manual_review":
                await complete_check(
                    session,
                    platform,
                    check,
                    request,
                    result="unable_to_verify",
                    method="official_registry",
                    assurance="self_declared",
                    source="university",
                    reason_code="university_no_reply",
                    environment="sandbox" if request.test_mode else "production",
                )
            done += 1
    return done


async def retention_sweep(session: AsyncSession, platform: Platform, settings: Settings) -> dict[str, int]:
    """Minimal retention (spec §10): card images within 24 h, national codes within 72 h, documents
    30 days after delivery, referee contacts 30 days after completion and answers per policy."""
    now = clock.now()
    counts = {
        "files": 0,
        "claims": 0,
        "contacts": 0,
        "responses": 0,
        "reports": 0,
        "views": 0,
        "shares": 0,
        "disputes": 0,
        "notices": 0,
        "invites": 0,
    }
    for upload in (
        await session.scalars(
            select(Upload).where(Upload.deleted_at.is_(None), Upload.delete_at.is_not(None), Upload.delete_at <= now)
        )
    ).all():
        try:
            await platform.delete_file(upload.id)
        except Problem:
            log.warning("file_delete_deferred", file_id=upload.id)
            continue
        upload.deleted_at = now
        audit(
            session,
            tenant_id="personal",
            actor="system",
            action="file.delete",
            target=upload.id,
            details={"kind": upload.kind},
        )
        counts["files"] += 1
    # documents of a check: 30 days after the report was delivered
    for report in (
        await session.scalars(
            select(Report).where(Report.delivered_at.is_not(None), Report.delivered_at <= now - timedelta(days=30))
        )
    ).all():
        check_ids = list((await session.scalars(select(Check.id).where(Check.request_id == report.request_id))).all())
        for upload in (
            await session.scalars(select(Upload).where(Upload.check_id.in_(check_ids), Upload.deleted_at.is_(None)))
        ).all():
            upload.delete_at = now
        for claim in (
            await session.scalars(
                select(Claim).where(Claim.check_id.in_(check_ids), Claim.claimed_value_enc.is_not(None))
            )
        ).all():
            claim.claimed_value_enc = (
                None  # the claimed value goes 30 days after delivery; the verified one stays with the result
            )
    # national code, mobile and work e-mail: at the end of the check, and at the latest after 72 hours
    for claim in (
        await session.scalars(
            select(Claim).where(
                Claim.purge_at.is_not(None), Claim.purge_at <= now, Claim.claimed_value_enc.is_not(None)
            )
        )
    ).all():
        claim.claimed_value_enc = None
        counts["claims"] += 1
    for referee in (
        await session.scalars(
            select(Referee).where(
                Referee.contact_purge_at.is_not(None), Referee.contact_purge_at <= now, Referee.contact_enc.is_not(None)
            )
        )
    ).all():
        referee.contact_enc = None
        counts["contacts"] += 1
    for response in (
        await session.scalars(
            select(ReferenceResponse).where(
                ReferenceResponse.retention_until.is_not(None), ReferenceResponse.retention_until <= now
            )
        )
    ).all():
        await session.delete(response)
        counts["responses"] += 1
    for report in (
        await session.scalars(select(Report).where(Report.retention_until.is_not(None), Report.retention_until <= now))
    ).all():
        if report.file_key:
            try:
                await platform.delete_file(report.file_key)
            except Problem:
                continue
        await session.delete(report)
        counts["reports"] += 1
    counts["views"] = await _deleted(
        session, delete(ShareView).where(ShareView.purge_at.is_not(None), ShareView.purge_at <= now)
    )
    counts["shares"] = await _deleted(session, delete(Share).where(Share.purge_at.is_not(None), Share.purge_at <= now))
    counts["disputes"] = await _deleted(
        session, delete(Dispute).where(Dispute.purge_at.is_not(None), Dispute.purge_at <= now)
    )
    for invite in (
        await session.scalars(
            select(CandidateInvite).where(
                CandidateInvite.status.in_(("expired", "declined", "accepted", "bounced")),
                CandidateInvite.updated_at <= now - timedelta(days=30),
            )
        )
    ).all():
        await session.delete(invite)
        counts["invites"] += 1
    await session.execute(
        update(OpsTask)
        .where(OpsTask.closed_at.is_not(None), OpsTask.closed_at <= now - timedelta(days=365))
        .values(notes_enc=None)
    )
    return counts


async def retry_metering(session: AsyncSession, platform: Platform) -> int:
    from tik_api.services.results import meter

    done = 0
    for check in (
        await session.scalars(
            select(Check)
            .where(Check.started_at.is_not(None), Check.billed_at.is_(None), Check.self_initiated.is_(False))
            .limit(200)
            .with_for_update(skip_locked=True)
        )
    ).all():
        request = await session.get(VerificationRequest, check.request_id)
        if request is None or request.test_mode or request.tenant_id == "personal":
            continue
        await meter(session, platform, check, request)
        done += int(check.billed_at is not None)
    return done


async def sync_grants(session: AsyncSession, platform: Platform) -> dict[str, int]:
    """Grants Core could not take at consent time are created now; revocations Core missed are retried."""
    counts = {"created": 0, "revoked": 0}
    for consent in (
        await session.scalars(
            select(CheckConsent)
            .where(CheckConsent.core_grant_id.is_(None), CheckConsent.revoked_at.is_(None))
            .with_for_update(skip_locked=True)
            .limit(100)
        )
    ).all():
        subject = await session.get(Subject, consent.subject_id)
        if subject is None:
            continue
        # Reproduce only the accepted checks. A declined or deferred check
        # elsewhere on the same request must never be added on a retry.
        choices = (
            await session.execute(
                select(Check.id, Check.type).where(
                    Check.tenant_id == consent.tenant_id,
                    Check.request_id == consent.request_id,
                    Check.consent_id == consent.id,
                    Check.subject_id == consent.subject_id,
                    Check.id.in_(consent.check_ids),
                )
            )
        ).all()
        if not choices or len(choices) != len(consent.check_ids):
            continue
        try:
            org = None if consent.tenant_id == "personal" else consent.tenant_id
            consent.core_grant_id = await platform.create_grant(
                idempotency_key=f"tik-consent:{consent.id}",
                user_id=subject.user_id,
                org_id=org,
                purpose=consents.GRANT_PURPOSE,
                resource=f"org:{org}" if org else f"user:{subject.user_id}",
                scope=sorted({kind for _, kind in choices}),
            )
            counts["created"] += 1
        except Problem:
            break
    for consent in (
        await session.scalars(
            select(CheckConsent)
            .where(CheckConsent.grant_revoke_pending.is_(True), CheckConsent.core_grant_id.is_not(None))
            .limit(100)
        )
    ).all():
        try:
            await platform.revoke_grant(str(consent.core_grant_id))
            consent.grant_revoke_pending = False
            counts["revoked"] += 1
        except Problem:
            break
    return counts


async def publish_status_lists(session: AsyncSession) -> int:
    now = clock.now()
    rows = (
        await session.scalars(
            select(StatusList).where((StatusList.dirty.is_(True)) | (StatusList.published_at.is_(None)))
        )
    ).all()
    for row in rows:
        row.published_at, row.dirty = now, False
    return len(rows)


async def credential_reminders(session: AsyncSession, platform: Platform, settings: Settings) -> int:
    """30 days before a credential expires the person is told what to do (spec §3 "validity")."""
    now = clock.now()
    sent = 0
    stmt = select(Credential).where(
        Credential.status == "active",
        Credential.expires_at.is_not(None),
        Credential.expires_at <= now + timedelta(days=30),
        Credential.expires_at > now,
        Credential.expiry_reminded_at.is_(None),
    )
    for credential in (await session.scalars(stmt)).all():
        credential.expiry_reminded_at = now
        await messaging.notify_user(
            platform,
            user_id=credential.user_id,
            kind="tik.credential_expiring",
            title_fa="تاریخ یکی از مدرک‌هایتان به‌زودی تمام می‌شود",
            title_en="A credential is about to expire",
            body_fa=credential.title,
            body_en=credential.title,
            link=messaging.web_link(settings, f"/wallet/credentials/{credential.id}"),
            key=f"expiring:{credential.id}",
        )
        sent += 1
    return sent


async def resume_waiting(session: AsyncSession, platform: Platform, settings: Settings) -> dict[str, int]:
    """Checks waiting for a provider continue when one is healthy; after 72 hours the person is offered
    the fallback path. Never a guessed result (spec §3 "provider unavailable")."""
    now = clock.now()
    counts = {"resumed": 0, "fallback_offered": 0}
    kinds = {"identity": "identity_match", "degree": "degree_registry", "certificate": "certificate_verifier"}
    for check in (
        await session.scalars(
            select(Check).where(Check.status == "awaiting_provider").with_for_update(skip_locked=True)
        )
    ).all():
        if await providers.healthy_for(session, kinds.get(check.type, "identity_match")):
            await session.execute(
                update(CheckJob)
                .where(CheckJob.check_id == check.id, CheckJob.status == "queued")
                .values(not_before=now)
            )
            counts["resumed"] += 1
        if (
            check.awaiting_since
            and now - check.awaiting_since > PROVIDER_FALLBACK_AFTER
            and not check.params.get("fallback_offered")
        ):
            check.params = {**check.params, "fallback_offered": True}
            subject = await session.get(Subject, check.subject_id) if check.subject_id else None
            if subject is not None:
                await messaging.notify_user(
                    platform,
                    user_id=subject.user_id,
                    kind="tik.provider_delay",
                    title_fa="هنوز منتظر جواب منبع هستیم",
                    title_en="Your check is still waiting for a provider",
                    body_fa="اگر بخواهید، می‌توانید سند بفرستید تا یک نفر آن را بررسی کند.",
                    body_en="If you prefer, you can start the alternative path with a human review.",
                    link=messaging.web_link(settings, "/wallet/verify/identity"),
                    key=f"delay:{check.id}",
                )
            counts["fallback_offered"] += 1
    return counts


async def sla_check(session: AsyncSession, platform: Platform, settings: Settings) -> dict[str, int]:
    """One alert when a request, a dispute or a notice is late (spec §4 "SLA timer")."""
    now = clock.now()
    counts = {"requests": 0, "disputes": 0, "notices": 0}
    for request in (
        await session.scalars(
            select(VerificationRequest).where(
                VerificationRequest.status.in_(("awaiting_consent", "in_progress")),
                VerificationRequest.due_at < now,
                VerificationRequest.sla_alerted_at.is_(None),
            )
        )
    ).all():
        request.sla_alerted_at = now
        await messaging.notify_user(
            platform,
            user_id=request.requested_by,
            kind="tik.request_late",
            title_fa="یک بررسی دیر شده است",
            title_en="A verification request is late",
            link=messaging.web_link(settings, f"/requests/{request.id}"),
            org_id=None if request.tenant_id == "personal" else request.tenant_id,
            key=f"late:{request.id}",
        )
        counts["requests"] += 1
    for dispute in (
        await session.scalars(
            select(Dispute).where(
                Dispute.status.in_(("open", "under_review")), Dispute.sla_due_at < now, Dispute.sla_alerted_at.is_(None)
            )
        )
    ).all():
        dispute.sla_alerted_at = now
        counts["disputes"] += 1
    for notice in (
        await session.scalars(
            select(CandidateNotice).where(
                CandidateNotice.status == "sent",
                CandidateNotice.response_due_at < now,
                CandidateNotice.alerted_at.is_(None),
            )
        )
    ).all():
        notice.alerted_at = now
        counts["notices"] += 1
    return counts


def next_due(*args: Any) -> Any:  # pragma: no cover - exported for the dev scheduler's tests
    return add_business_days(*args)


_ = (CHECK_FINAL, new_id)
