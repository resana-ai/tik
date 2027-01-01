"""Check inputs and the work that follows: queue a job, open a manual task, send a form (spec §3, §4)."""

import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import rules
from tik_api.domain.calendar import add_business_days
from tik_api.domain.statuses import CHECK_FINAL, CheckStatus
from tik_api.domain.tokens import hash_token, new_token
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import PERSONAL, Check, CheckConsent, CheckJob, Claim, Subject, Upload, VerificationRequest
from tik_api.models.people import CompanyDomain, EmploymentConfirmation, OpsTask
from tik_api.platform import Platform
from tik_api.schemas.checks import (
    CheckInputsIn,
    DegreeInputs,
    EmploymentInputs,
    IdentityInputs,
    InputsOut,
    OtpChallengeOut,
)
from tik_api.security import Principal
from tik_api.services import lifecycle, messaging, providers, stepup
from tik_api.services.common import audit, hmac_of, normalize_contact, seal, unseal
from tik_api.settings import Settings
from tik_common.names import name_key
from tik_common.national_id import validated_national_id

log = structlog.get_logger()

OPS_SLA = {  # (business days, priority)
    "identity_fallback_review": (1, 2), "degree_inquiry": (20, 5), "hr_contact_discovery": (2, 4),
    "document_review": (2, 4), "fraud_review": (2, 3), "dispute_review": (5, 1), "domain_confirmation": (2, 4),
}  # fmt: skip
TWO_PERSON = frozenset({"identity_fallback_review", "dispute_review"})


async def owned_check(
    session: AsyncSession, principal: Principal, check_id: str
) -> tuple[Check, VerificationRequest, CheckConsent | None]:
    """The check of the signed-in person; anyone else gets 404 (never a hint that it exists)."""
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    check = await session.get(Check, check_id, with_for_update=True)
    if check is None or subject is None or check.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    request = await session.get(VerificationRequest, check.request_id)
    if request is None:  # pragma: no cover - foreign key
        raise Problem(404, "not-found", "Not found")
    consent = await session.get(CheckConsent, check.consent_id) if check.consent_id else None
    return check, request, consent


def require_consent(consent: CheckConsent | None) -> CheckConsent:
    if consent is None or consent.revoked_at is not None:
        raise Problem(403, "consent-required", "No active consent for this check")
    return consent


async def put_claim(
    session: AsyncSession,
    check: Check,
    field: str,
    *,
    claimed: str | None = None,
    verified: str | None = None,
    match: str | None = None,
    purge_at: Any = None,
) -> Claim:
    claim = await session.scalar(select(Claim).where(Claim.check_id == check.id, Claim.field == field))
    if claim is None:
        claim = Claim(id=new_id("clm"), tenant_id=check.tenant_id, check_id=check.id, field=field)
        session.add(claim)
    if claimed is not None:
        claim.claimed_value_enc = seal(check.tenant_id, claimed)
    if verified is not None:
        claim.verified_value_enc = seal(check.tenant_id, verified)
    if match is not None:
        claim.match = match
    if purge_at is not None:
        claim.purge_at = purge_at
    await session.flush()
    return claim


async def read_claims(session: AsyncSession, check: Check, *, side: str = "claimed") -> dict[str, str]:
    out: dict[str, str] = {}
    for claim in (await session.scalars(select(Claim).where(Claim.check_id == check.id))).all():
        token = claim.claimed_value_enc if side == "claimed" else claim.verified_value_enc
        if token:
            out[claim.field] = unseal(check.tenant_id, token)
    return out


async def link_uploads(session: AsyncSession, user_id: str, file_ids: list[str], check: Check) -> list[Upload]:
    uploads: list[Upload] = []
    for file_id in file_ids:
        upload = await session.get(Upload, file_id)
        if upload is None or upload.user_id != user_id or upload.deleted_at is not None:
            raise Problem(422, "validation-error", "A file was not found among your uploads", file_id=file_id)
        if upload.scan == "infected":
            raise Problem(422, "file-infected", "The file did not pass the safety scan")
        upload.check_id = check.id
        uploads.append(upload)
    return uploads


def new_ops_task(
    kind: str,
    *,
    check: Check | None = None,
    tenant_id: str,
    context: dict[str, Any] | None = None,
    dispute_id: str | None = None,
    note: str | None = None,
) -> OpsTask:
    days, priority = OPS_SLA[kind]
    return OpsTask(
        id=new_id("ops"),
        tenant_id=tenant_id,
        check_id=check.id if check else None,
        dispute_id=dispute_id,
        kind=kind,
        priority=priority,
        status="open",
        needs_two_person=kind in TWO_PERSON or kind == "dispute_review",
        context=context or {},
        sla_due_at=add_business_days(clock.now(), days),
        notes_enc=seal(tenant_id, note) if note else None,
    )


async def identity_attempts_ok(session: AsyncSession, subject_id: str) -> None:
    """3 attempts in 24 hours and 5 in a month, per account (spec §3 "attempt cap")."""
    now = clock.now()
    day = await session.scalar(
        select(func.count())
        .select_from(Check)
        .where(
            Check.subject_id == subject_id, Check.type == "identity", Check.attempted_at >= now - timedelta(hours=24)
        )
    )
    month = await session.scalar(
        select(func.count())
        .select_from(Check)
        .where(Check.subject_id == subject_id, Check.type == "identity", Check.attempted_at >= now - timedelta(days=30))
    )
    if int(day or 0) >= 3 or int(month or 0) >= 5:
        raise Problem(429, "identity-attempts-exceeded", "Too many identity attempts", retry_after=3600)


async def enqueue_job(
    session: AsyncSession, check: Check, consent: CheckConsent, *, not_before: Any = None
) -> CheckJob:
    """Queue the check for the worker. The database refuses this for a revoked consent (trigger)."""
    require_consent(consent)
    attempt = (
        int(await session.scalar(select(func.count()).select_from(CheckJob).where(CheckJob.check_id == check.id)) or 0)
        + 1
    )
    job = CheckJob(
        id=new_id("job"),
        tenant_id=check.tenant_id,
        check_id=check.id,
        consent_id=consent.id,
        attempt=attempt,
        status="queued",
        not_before=not_before or clock.now(),
        idempotency_key=f"{check.id}:{attempt}",
        deadline_at=clock.now() + timedelta(hours=72),
    )
    session.add(job)
    if CheckStatus(check.status) is not CheckStatus.QUEUED:
        lifecycle.set_check_status(check, CheckStatus.QUEUED, awaiting_since=None)
    check.inputs_complete = True
    await session.flush()
    return job


async def submit_inputs(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    check_id: str,
    body: CheckInputsIn,
) -> InputsOut:
    check, request, consent = await owned_check(session, principal, check_id)
    consent = require_consent(consent)
    if CheckStatus(check.status) is not CheckStatus.AWAITING_INPUT:
        raise Problem(409, "invalid-transition", "Not allowed in the current status", detail=f"{check.status}")
    await providers.require_checks(session, settings, [check.type])
    inputs = body.for_type(check.type)
    if inputs is None:
        raise Problem(422, "validation-error", f"The {check.type} inputs are required")
    handlers: dict[str, Callable[..., Awaitable[InputsOut]]] = {
        "identity": _identity,
        "degree": _degree,
        "employment": _employment,
        "certificate": _certificate,
    }
    handler = handlers.get(check.type)
    if handler is None:
        raise Problem(422, "validation-error", "References are added with the referees endpoint")
    out = await handler(session, platform, settings, principal, check, request, consent, inputs)
    audit(
        session,
        tenant_id=check.tenant_id,
        actor=principal.sub,
        agent=principal.agent,
        action="check.inputs",
        target=check.id,
    )
    return out


async def _challenge(
    platform: Platform, *, purpose: str, destination: str, bound: str, lang: str = "fa"
) -> OtpChallengeOut:
    challenge = await stepup.start(platform, purpose=purpose, destination=destination, bound_to=bound, locale=lang)
    return OtpChallengeOut(
        challenge_id=challenge.id, destination_masked=challenge.destination_masked, expires_at=challenge.expires_at
    )


async def _identity(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    check: Check,
    request: VerificationRequest,
    consent: CheckConsent,
    data: IdentityInputs,
) -> InputsOut:
    code = validated_national_id(data.national_id)
    if code is None:  # before any provider call, and without leaking what was wrong
        raise Problem(422, "invalid-national-id", "The national code is not valid")
    subject = await session.get(Subject, check.subject_id) if check.subject_id else None
    if subject is None:  # pragma: no cover
        raise Problem(404, "not-found", "Not found")
    await identity_attempts_ok(session, subject.id)
    user = await platform.get_user(principal.sub)
    mobile_raw = data.mobile or user.phone
    mobile = normalize_contact(mobile_raw or "")
    if mobile is None or mobile[0] != "mobile":
        raise Problem(422, "invalid-contact", "A valid Iranian mobile number is required")
    nid_hmac, mobile_hmac = hmac_of("national_id", code), hmac_of("mobile", mobile[1])
    check.attempted_at = clock.now()
    check.method = "provider_match"
    await put_claim(session, check, "national_id", claimed=code, purge_at=clock.now() + timedelta(hours=72))
    await put_claim(session, check, "mobile", claimed=mobile[1], purge_at=clock.now() + timedelta(hours=72))
    if data.name_en:
        await put_claim(session, check, "name_en", claimed=data.name_en.strip())
    check.params = {**check.params, "national_id_hmac": nid_hmac, "mobile_hmac": mobile_hmac}
    subject.mobile_hmac = mobile_hmac
    files = [f for f in (data.card_front_file_id, data.card_back_file_id) if f]
    if files:
        uploads = await link_uploads(session, principal.sub, files, check)
        for upload in uploads:
            upload.delete_at = clock.now() + timedelta(
                hours=72
            )  # a bound; the job removes it 24 h after the check ends
        check.params = {**check.params, "card_files": [u.id for u in uploads]}
    bound = stepup.binding("identity", check.id, nid_hmac)
    try:
        challenge = await _challenge(
            platform, purpose="identity", destination=mobile[1], bound=bound, lang=request.locale
        )
    except Problem as exc:
        if exc.status != 503 or not settings.otp_email_fallback or not user.email:  # only a dev stack without SMS
            raise
        challenge = await _challenge(
            platform, purpose="identity", destination=user.email, bound=bound, lang=request.locale
        )
        check.params = {**check.params, "otp_channel": "email_fallback"}  # said honestly in the result's source
    return InputsOut(check_id=check.id, status=check.status, next="otp", challenge=challenge)


async def confirm_identity_otp(
    session: AsyncSession, platform: Platform, principal: Principal, check_id: str, challenge_id: str, code: str
) -> InputsOut:
    check, _request, consent = await owned_check(session, principal, check_id)
    consent = require_consent(consent)
    nid_hmac = check.params.get("national_id_hmac")
    if check.type != "identity" or not nid_hmac or CheckStatus(check.status) is not CheckStatus.AWAITING_INPUT:
        raise Problem(409, "check-not-ready", "The check is not ready for this")
    token = await stepup.verify(platform, otp_id=challenge_id, code=code)
    if not await platform.check_step_up(
        token, purpose="identity", bind_hash=stepup.binding("identity", check.id, nid_hmac)
    ):
        raise Problem(422, "otp-invalid", "Invalid or expired code")
    await enqueue_job(session, check, consent)
    return InputsOut(check_id=check.id, status=check.status, next="queued")


def degree_digest(file_ids: list[str], university: str, degree_number: str | None) -> str:
    """What the signed authorisation to write to a university is bound to: this document and this degree."""
    return hashlib.sha256(
        json.dumps([*file_ids, university, degree_number or ""], ensure_ascii=False).encode()
    ).hexdigest()


async def _degree(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    check: Check,
    request: VerificationRequest,
    consent: CheckConsent,
    data: DegreeInputs,
) -> InputsOut:
    uploads = await link_uploads(session, principal.sub, data.document_file_ids, check)
    digest = degree_digest([u.id for u in uploads], data.university, data.degree_number)
    # a university inquiry needs the person's signed authorisation, bound to this document (spec §3)
    await stepup.require(
        platform,
        principal,
        purpose="degree_authorization",
        bound_to=stepup.binding("degree_authorization", check.id, digest),
    )
    for name, value in (
        ("institution", data.university),
        ("degree", data.level),
        ("field", data.field),
        ("graduation_year", str(data.graduation_year)),
        ("degree_number", data.degree_number or ""),
    ):
        if value:
            await put_claim(session, check, name, claimed=value)
    check.params = {
        **check.params,
        "abroad": data.abroad,
        "authorization": digest[:16],
        "files": [u.id for u in uploads],
    }
    check.method = "document_review" if data.abroad else "official_registry"
    if data.abroad:  # abroad: a document review only (spec §3), never a guess
        lifecycle.set_check_status(check, CheckStatus.QUEUED)
        lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
        session.add(
            new_ops_task(
                "document_review", check=check, tenant_id=check.tenant_id, context={"type": "degree", "abroad": True}
            )
        )
        return InputsOut(check_id=check.id, status=check.status, next="manual_review")
    await enqueue_job(session, check, consent)
    return InputsOut(check_id=check.id, status=check.status, next="queued")


async def verified_domains(session: AsyncSession, company: str) -> set[str]:
    key = name_key(company)
    return set(
        (
            await session.scalars(
                select(CompanyDomain.domain).where(CompanyDomain.company_key == key, CompanyDomain.status == "active")
            )
        ).all()
    )


async def _employment(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    check: Check,
    request: VerificationRequest,
    consent: CheckConsent,
    data: EmploymentInputs,
) -> InputsOut:
    period = f"{data.period_from}.." + (data.period_to or "")
    for name, value in (
        ("employer", data.employer),
        ("title", data.title),
        ("period", period),
        ("employment_type", data.employment_type),
        ("current", "true" if data.current else "false"),
    ):
        await put_claim(session, check, name, claimed=value)
    uploads = (
        await link_uploads(session, principal.sub, data.document_file_ids, check) if data.document_file_ids else []
    )
    check.params = {**check.params, "input_method": data.method, "files": [u.id for u in uploads]}
    domains = await verified_domains(session, data.employer)

    if data.method == "work_email":
        assert data.work_email  # validated by the schema
        found = normalize_contact(data.work_email)
        if found is None or found[0] != "email":
            raise Problem(422, "invalid-contact", "The e-mail address is not valid")
        domain = rules.email_domain(found[1])
        if rules.is_public_mail_domain(domain):  # a public domain proves nothing about an employer
            raise Problem(422, "work-email-domain", "This e-mail domain cannot be tied to a company")
        await put_claim(session, check, "work_email", claimed=found[1], purge_at=clock.now() + timedelta(hours=72))
        check.method = "work_email"
        bound = stepup.binding("work_email", check.id, hmac_of("email", found[1]))
        challenge = await _challenge(
            platform, purpose="work_email", destination=found[1], bound=bound, lang=request.locale
        )
        return InputsOut(check_id=check.id, status=check.status, next="work_email_otp", challenge=challenge)

    if data.method == "employer_confirmation":
        check.method = "employer_confirmation"
        contact = normalize_contact(data.hr_contact or "")
        source = None
        if contact and contact[0] == "email":
            source = rules.independent_contact_source(
                contact_domain=rules.email_domain(contact[1]), verified_domains=domains
            )
        lifecycle.set_check_status(check, CheckStatus.QUEUED)
        if source and contact:
            await open_confirmation(
                session, platform, settings, check, request, contact_value=contact[1], source=source
            )
            lifecycle.set_check_status(check, CheckStatus.IN_PROGRESS)
            return InputsOut(check_id=check.id, status=check.status, next="waiting_for_source")
        # a contact only the candidate supplied is not independent: a person finds one (spec §4)
        hint = contact[1] if contact else None
        lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
        session.add(
            new_ops_task(
                "hr_contact_discovery",
                check=check,
                tenant_id=check.tenant_id,
                context={"employer": data.employer, "candidate_supplied_contact": bool(hint), "period": period},
                note=hint,
            )
        )
        return InputsOut(check_id=check.id, status=check.status, next="manual_review")

    # an insurance record or a client's contract or invoice: a person reviews the document
    check.method = "document_review"
    lifecycle.set_check_status(check, CheckStatus.QUEUED)
    lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
    session.add(
        new_ops_task(
            "document_review",
            check=check,
            tenant_id=check.tenant_id,
            context={"type": "employment", "document": data.method},
        )
    )
    return InputsOut(check_id=check.id, status=check.status, next="manual_review")


async def confirm_work_email(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    check_id: str,
    challenge_id: str,
    code: str,
) -> InputsOut:
    from tik_api.services import results

    check, request, consent = await owned_check(session, principal, check_id)
    require_consent(consent)
    claims = await read_claims(session, check)
    email = claims.get("work_email")
    if check.type != "employment" or not email or CheckStatus(check.status) is not CheckStatus.AWAITING_INPUT:
        raise Problem(409, "check-not-ready", "The check is not ready for this")
    token = await stepup.verify(platform, otp_id=challenge_id, code=code)
    if not await platform.check_step_up(
        token, purpose="work_email", bind_hash=stepup.binding("work_email", check.id, hmac_of("email", email))
    ):
        raise Problem(422, "otp-invalid", "Invalid or expired code")
    lifecycle.set_check_status(check, CheckStatus.QUEUED)
    domain = rules.email_domain(email)
    domains = await verified_domains(session, claims.get("employer", ""))
    if domain in domains:  # the address is proven and its domain belongs to the claimed company
        lifecycle.set_check_status(check, CheckStatus.IN_PROGRESS)
        await results.complete_check(
            session,
            platform,
            check,
            request,
            result="verified",
            method="work_email",
            assurance="source_verified",
            source="work_email_otp",
            verified={
                "employer": claims.get("employer", ""),
                "title": claims.get("title", ""),
                "period": claims.get("period", ""),
            },
            claimed=claims,
        )
        return InputsOut(check_id=check.id, status=check.status, next="done")
    lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)  # a person confirms the domain belongs to the company
    session.add(
        new_ops_task(
            "domain_confirmation",
            check=check,
            tenant_id=check.tenant_id,
            context={"employer": claims.get("employer"), "domain": domain},
        )
    )
    return InputsOut(check_id=check.id, status=check.status, next="manual_review")


async def open_confirmation(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    check: Check,
    request: VerificationRequest,
    *,
    contact_value: str,
    source: str,
) -> EmploymentConfirmation:
    """The one-minute form for an independently found HR contact; the link is sent once and again
    at 48 and 96 hours (reminders job)."""
    token = new_token()
    claims = await read_claims(session, check)
    confirmation = EmploymentConfirmation(
        id=new_id("emc"),
        tenant_id=check.tenant_id,
        check_id=check.id,
        contact_enc=seal(check.tenant_id, contact_value),
        contact_hmac=hmac_of("email", contact_value),
        contact_source=source,
        token_hash=hash_token(token),
        expires_at=clock.now() + timedelta(days=7),
        status="sent",
        last_sent_at=clock.now(),
    )
    session.add(confirmation)
    link = messaging.portal_link(settings, f"/e/{token}", lang=request.locale)
    candidate = request.candidate_name or ""
    confirmation.message_id = await messaging.send_to_contact(
        platform,
        kind="email",
        value=contact_value,
        channel="email",
        link=link,
        lang=request.locale,
        subject_fa="تأیید سابقه‌ی همکاری (یک دقیقه)",
        subject_en="Confirm a work record (one minute)",
        email_body_fa=f"لطفاً عنوان شغلی و زمان همکاری «{candidate}» با «{claims.get('employer', '')}» را تأیید یا اصلاح کنید. فقط همین دو مورد را می‌پرسیم.",
        email_body_en=f"You are asked to confirm or correct the title and period of employment of “{candidate}” at “{claims.get('employer', '')}”. Only those two things are asked.",
        org_id=None,
        key=f"emc:{confirmation.id}:0",
    )
    await session.flush()
    return confirmation


async def _certificate(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    check: Check,
    request: VerificationRequest,
    consent: CheckConsent,
    data: Any,
) -> InputsOut:
    for name, value in (
        ("name", data.name),
        ("issuer", data.issuer),
        ("issued_on", data.issued_on),
        ("expires_on", data.expires_on or ""),
        ("verification_ref", data.verification_ref or ""),
    ):
        if value:
            await put_claim(session, check, name, claimed=value)
    uploads = (
        await link_uploads(session, principal.sub, data.document_file_ids, check) if data.document_file_ids else []
    )
    check.params = {**check.params, "files": [u.id for u in uploads]}
    if data.verification_ref:  # the issuer's own public page or API: the worker fetches it
        check.method = "official_registry"
        await enqueue_job(session, check, consent)
        return InputsOut(check_id=check.id, status=check.status, next="queued")
    check.method = "document_review"
    lifecycle.set_check_status(check, CheckStatus.QUEUED)
    lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
    session.add(
        new_ops_task("document_review", check=check, tenant_id=check.tenant_id, context={"type": "certificate"})
    )
    return InputsOut(check_id=check.id, status=check.status, next="manual_review")


def is_final(check: Check) -> bool:
    return CheckStatus(check.status) in CHECK_FINAL


_ = PERSONAL
