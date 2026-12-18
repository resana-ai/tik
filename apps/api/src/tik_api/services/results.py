"""The worker's side of a check: claim a job, report a result, complete a check (spec §4 internal API).

Everything that decides a result's honesty labels is here: where it came from (``source``), how
(``method``), how sure (``assurance_level``) and whether it is real or a sandbox answer. A result
never exists for a check whose consent was withdrawn.
"""

import re
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import rules
from tik_api.domain.statuses import CHECK_FINAL, CheckStatus
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import (
    PERSONAL,
    Check,
    CheckConsent,
    CheckJob,
    Claim,
    ProviderTxn,
    Subject,
    Upload,
    VerificationRequest,
)
from tik_api.platform import Platform
from tik_api.schemas.checks import ResultIn
from tik_api.services import checks as check_service
from tik_api.services import lifecycle, messaging, wallet
from tik_api.services.common import audit, emit, hmac_of, seal, unseal
from tik_api.services.reports import LABELS_EN, LABELS_FA
from tik_api.settings import Settings, get_settings
from tik_common.names import transliterate

log = structlog.get_logger()
EXPLAIN_PROMPT = "prompts/tik/explain-discrepancy"
SENSITIVE_CLAIMS = ("national_id", "mobile", "work_email")  # gone from the database the moment a check ends


async def claim_next_job(
    session: AsyncSession, platform: Platform, worker_id: str, kinds: list[str]
) -> dict[str, Any] | None:
    """The next due job whose consent is still active, as the worker needs it to run (decrypted
    inputs only for this check, only now). ``FOR UPDATE SKIP LOCKED`` lets workers share the queue."""
    now = clock.now()
    stmt = (
        select(CheckJob)
        .where(CheckJob.status == "queued", CheckJob.not_before <= now)
        .order_by(CheckJob.not_before)
        .limit(10)
        .with_for_update(skip_locked=True)
    )
    for job in (await session.scalars(stmt)).all():
        check = await session.get(Check, job.check_id, with_for_update=True)
        consent = await session.get(CheckConsent, job.consent_id)
        if (
            check is None
            or consent is None
            or consent.revoked_at is not None
            or CheckStatus(check.status) in CHECK_FINAL
        ):
            job.status = "cancelled"  # revoked or finished meanwhile: never run
            continue
        if kinds and check.type not in kinds:
            continue
        request = await session.get(VerificationRequest, check.request_id)
        if request is None:  # pragma: no cover
            continue
        job.status, job.locked_at, job.locked_by = "locked", now, worker_id[:80]
        if CheckStatus(check.status) is not CheckStatus.IN_PROGRESS:
            lifecycle.set_check_status(check, CheckStatus.IN_PROGRESS, awaiting_since=None)
        if check.started_at is None:
            check.started_at = now
        await meter(session, platform, check, request)
        return {
            "job_id": job.id,
            "check_id": check.id,
            "type": check.type,
            "method": check.method,
            "attempt": job.attempt,
            "idempotency_key": job.idempotency_key,
            "environment": "sandbox" if request.test_mode else "production",
            "test_mode": request.test_mode,
            "request_id": request.id,
            "locale": request.locale,
            "deadline_at": job.deadline_at,
            "inputs": await job_inputs(session, platform, check, request),
        }
    return None


async def meter(session: AsyncSession, platform: Platform, check: Check, request: VerificationRequest) -> None:
    """Usage is reported once, when a check starts running: a candidate who never consents costs nothing."""
    if check.billed_at is not None or request.tenant_id == PERSONAL or request.test_mode:
        return
    try:
        await platform.report_usage(
            org_id=request.tenant_id, unit=f"check.{check.type}", quantity=1, idempotency_key=f"tik-check-{check.id}"
        )
    except Problem:
        log.warning("usage_deferred", check_id=check.id)  # the metering job retries; the work goes on
        return
    check.billed_at = clock.now()


async def job_inputs(
    session: AsyncSession, platform: Platform, check: Check, request: VerificationRequest
) -> dict[str, Any]:
    claims = await check_service.read_claims(session, check)
    data: dict[str, Any] = {
        **claims,
        "files": list(check.params.get("files", [])),
        "card_files": list(check.params.get("card_files", [])),
    }
    if check.type == "identity" and check.subject_id:
        subject = await session.get(Subject, check.subject_id)
        if subject is not None:
            try:
                data["account_name"] = (await platform.get_user(subject.user_id)).name
            except Problem:
                data["account_name"] = request.candidate_name
        data["expected_name"] = data.get("account_name") or request.candidate_name
    return data


async def record_result(
    session: AsyncSession, platform: Platform, settings: Settings, check_id: str, body: ResultIn
) -> Check:
    check = await session.get(Check, check_id, with_for_update=True)
    job = await session.get(CheckJob, body.job_id, with_for_update=True)
    if check is None or job is None or job.check_id != check_id:
        raise Problem(404, "not-found", "Not found")
    consent = await session.get(CheckConsent, job.consent_id)
    if consent is None or consent.revoked_at is not None or job.status == "cancelled":
        raise Problem(410, "consent-revoked", "Consent for this check was revoked")  # the result is dropped
    if job.status != "locked":
        raise Problem(409, "invalid-transition", "The job is not running")
    request = await session.get(VerificationRequest, check.request_id)
    assert request is not None
    for txn in body.txns:
        session.add(
            ProviderTxn(
                id=new_id("ptx"),
                provider=txn.provider,
                kind=txn.kind,
                check_id=check.id,
                result_code=txn.result_code,
                cost=txn.cost,
                latency_ms=txn.latency_ms,
                attempt=txn.attempt,
                environment=txn.environment,
            )
        )
        check.evidence_refs = [*check.evidence_refs, f"{txn.provider}:{txn.result_code}"][-10:]
    now = clock.now()
    if body.outcome == "awaiting_provider":  # all providers down: honest waiting, never a guess
        job.status, job.last_error = "queued", "provider_unavailable"
        job.not_before = now + timedelta(seconds=body.retry_after_seconds or 300)
        if CheckStatus(check.status) is not CheckStatus.AWAITING_PROVIDER:
            lifecycle.set_check_status(check, CheckStatus.AWAITING_PROVIDER, awaiting_since=check.awaiting_since or now)
        if check.awaiting_since and now - check.awaiting_since > timedelta(hours=72):
            check.params = {**check.params, "fallback_offered": True}
        return check
    if body.outcome == "retry":
        job.status, job.last_error = "queued", body.reason_code or "transient"
        job.attempt += 1
        job.idempotency_key = f"{check.id}:{job.attempt}"
        job.not_before = now + timedelta(seconds=min(2 ** min(job.attempt, 12) * 30, 6 * 3600))
        if job.deadline_at and job.not_before > job.deadline_at:  # transient errors stop after 72 hours
            job.status = "failed"
            await complete_check(
                session,
                platform,
                check,
                request,
                result="unable_to_verify",
                method=check.method,
                assurance="self_declared",
                source=body.source,
                reason_code="no_response",
                environment=body.environment,
            )
        return check
    job.status = "done"
    if body.outcome == "manual_review":
        kind = body.ops_kind or "document_review"
        if CheckStatus(check.status) is not CheckStatus.MANUAL_REVIEW:
            lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
        session.add(check_service.new_ops_task(kind, check=check, tenant_id=check.tenant_id, context=body.ops_context))
        return check
    if body.outcome == "failed" and body.ops_kind:
        lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
        session.add(
            check_service.new_ops_task(body.ops_kind, check=check, tenant_id=check.tenant_id, context=body.ops_context)
        )
        return check
    result = body.result or "unable_to_verify"
    assurance = body.assurance_level or rules.assurance_for(
        body.method or check.method, has_source=result != "unable_to_verify"
    )
    await complete_check(
        session,
        platform,
        check,
        request,
        result=result,
        method=body.method or check.method,
        assurance=assurance,
        source=body.source,
        verified=body.verified,
        matches=dict(body.matches),
        reason_code=body.reason_code,
        environment=body.environment,
        claimed=await check_service.read_claims(session, check),
    )
    return check


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", text))


async def explain(
    platform: Platform, claimed: dict[str, str], verified: dict[str, str], org_id: str | None, lang: str
) -> dict[str, str]:
    """A neutral sentence about a discrepancy: a model's if it answers faithfully, else the fixed template."""
    template = rules.explain_discrepancy(claimed, verified, LABELS_FA, LABELS_EN)
    payload = {"claimed": claimed, "verified": verified}
    output = await platform.run_prompt(prompt_id=EXPLAIN_PROMPT, payload=payload, org_id=org_id, locale=lang)
    if not output or not isinstance(output.get("fa"), str) or not isinstance(output.get("en"), str):
        return template
    allowed = _numbers(" ".join([*claimed.values(), *verified.values()]))
    for text in (output["fa"], output["en"]):
        if not _numbers(text) <= allowed or len(text) > 600:  # a model may not bring a figure of its own
            return template
    return {"fa": output["fa"].strip(), "en": output["en"].strip()}


async def complete_check(
    session: AsyncSession,
    platform: Platform,
    check: Check,
    request: VerificationRequest,
    *,
    result: str,
    method: str | None,
    assurance: str,
    source: str | None,
    verified: dict[str, str] | None = None,
    matches: dict[str, str] | None = None,
    reason_code: str | None = None,
    environment: str = "production",
    claimed: dict[str, str] | None = None,
) -> Check:
    """Record the final result of a check and everything that follows from it."""
    verified = verified or {}
    now = clock.now()
    sandbox = environment == "sandbox" or request.test_mode
    if CheckStatus(check.status) not in {CheckStatus.IN_PROGRESS, CheckStatus.MANUAL_REVIEW, CheckStatus.QUEUED}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status", detail=check.status)
    if CheckStatus(check.status) is CheckStatus.QUEUED:
        lifecycle.set_check_status(check, CheckStatus.IN_PROGRESS)

    if check.type == "identity" and result == "verified" and check.subject_id:
        # one verified identity per national code: a code another account holds goes to a person and
        # never reveals that account (spec §3 "attempt cap")
        subject = await session.get(Subject, check.subject_id)
        assert subject is not None
        nid = check.params.get("national_id_hmac")
        try:
            async with session.begin_nested():
                if not sandbox:
                    subject.national_id_hmac = nid
                    subject.identity_level = "source_verified" if assurance == "source_verified" else assurance
                else:
                    subject.identity_level = "sandbox"
                subject.display_name_fa = verified.get("name_fa") or subject.display_name_fa
                subject.display_name_en = verified.get("name_en") or subject.display_name_en
                subject.identity_verified_at, subject.identity_source = now, source
                await session.flush()
        except IntegrityError:
            lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
            session.add(
                check_service.new_ops_task(
                    "identity_fallback_review",
                    check=check,
                    tenant_id=check.tenant_id,
                    context={"reason": "national_id_conflict"},
                )
            )
            await purge_sensitive(session, check)
            return check

    for field, value in verified.items():
        await check_service.put_claim(session, check, field, verified=value, match=(matches or {}).get(field))
    check.result, check.method, check.assurance_level = result, method, assurance
    check.source = (
        f"{source}+otp:email_fallback" if source and check.params.get("otp_channel") == "email_fallback" else source
    )
    check.environment = "sandbox" if sandbox else "production"
    check.completed_at, check.expires_at = now, rules.check_expiry(check.type, now)
    check.reason_code = reason_code if result == "unable_to_verify" else None
    if sandbox and not check.reason_code:
        check.reason_code = None
    explanation: dict[str, str] | None = None
    if result == "discrepancy" and claimed:
        shown = {
            k: claimed[k]
            for k in verified
            if k in claimed
            and k in {"title", "period", "employer", "institution", "degree", "field", "graduation_year"}
        }
        shown_verified = {k: verified[k] for k in shown}
        if shown_verified:
            explanation = await explain(
                platform,
                shown,
                shown_verified,
                None if request.tenant_id == PERSONAL else request.tenant_id,
                request.locale,
            )
    elif result == "unable_to_verify":
        explanation = rules.neutral_reason(reason_code)
    if explanation is None and sandbox:
        explanation = rules.neutral_reason("sandbox")
    check.explanation = explanation
    if CheckStatus(check.status) is CheckStatus.QUEUED:  # pragma: no cover - handled above
        lifecycle.set_check_status(check, CheckStatus.IN_PROGRESS)
    lifecycle.set_check_status(check, CheckStatus.COMPLETED)
    await session.execute(
        update(CheckJob)
        .where(CheckJob.check_id == check.id, CheckJob.status.in_(("queued", "locked")))
        .values(status="done")
    )
    await purge_sensitive(session, check)
    for upload in (
        await session.scalars(
            select(Upload).where(Upload.check_id == check.id, Upload.kind.in_(("id_card_front", "id_card_back")))
        )
    ).all():
        upload.delete_at = now + timedelta(hours=24)  # the card image goes within 24 hours (spec §10)
    lifecycle.emit_check_completed(session, check, request, now)
    audit(
        session,
        tenant_id=check.tenant_id,
        actor="system",
        action="check.complete",
        target=check.id,
        details={"type": check.type, "result": result, "assurance": assurance, "env": check.environment},
    )
    await lifecycle.recompute_request(session, request)
    if request.tenant_id == PERSONAL and result == "verified":
        credential = await wallet.issue_from_check(
            session, check, settings=get_settings()
        )  # a person's own check fills the wallet
        if credential is not None:
            await messaging.notify_user(
                platform,
                user_id=request.requested_by,
                kind="tik.credential_issued",
                title_fa="یک مدرک جدید در کیف شماست",
                title_en="A new credential in your wallet",
                body_fa=credential.title,
                body_en=credential.title,
                link=messaging.web_link(get_settings(), f"/wallet/credentials/{credential.id}"),
                key=f"issued:{credential.id}",
            )
    elif request.tenant_id != PERSONAL:
        await messaging.notify_user(
            platform,
            user_id=request.requested_by,
            kind="tik.check_completed",
            title_fa="یک بررسی تمام شد",
            title_en="A check completed",
            link=messaging.web_link(get_settings(), f"/requests/{request.id}"),
            org_id=request.tenant_id,
            key=f"done:{check.id}",
        )
    return check


async def purge_sensitive(session: AsyncSession, check: Check) -> None:
    """National code, mobile and work e-mail leave the database when the check ends; only the keyed
    hash on the subject remains (spec §10)."""
    for claim in (
        await session.scalars(select(Claim).where(Claim.check_id == check.id, Claim.field.in_(SENSITIVE_CLAIMS)))
    ).all():
        claim.claimed_value_enc = claim.verified_value_enc = None


def suggest_name_en(name_fa: str) -> list[str]:
    return list(transliterate(name_fa).forms)


_ = (hmac_of, seal, unseal, emit)
