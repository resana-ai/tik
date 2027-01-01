"""References: the candidate adds referees, referees answer without an account, the worker redacts
and summarises, the check closes (spec §3 "references", §4 ``tik-references``).

A referee consents for themselves, sees who asks and who will read the answers, can decline with one
tap at no cost to the candidate, and their free text is redacted before any employer sees it. The
rule-based redaction here is the floor; the worker may add model spans and a summary on top.
"""

import json
from datetime import datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import questionnaires
from tik_api.domain.statuses import REFERENCE_TRANSITIONS, CheckStatus, ReferenceStatus, ensure_transition
from tik_api.domain.tokens import hash_token, new_token
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import Check, CheckConsent, Subject, VerificationRequest
from tik_api.models.people import OpsTask, QuestionnaireTemplate, Referee, ReferenceResponse, ReferenceSummary
from tik_api.platform import Platform
from tik_api.schemas.checks import RefereeIn, ReferencePointIn, ReferenceSummaryIn
from tik_api.security import Principal
from tik_api.services import checks as check_service
from tik_api.services import lifecycle, messaging, providers, reports, stepup, wallet
from tik_api.services.common import audit, contact_hmac, emit, hmac_of, normalize_contact, seal, unseal
from tik_api.settings import Settings
from tik_common import fraud, redaction

log = structlog.get_logger()
LIVE = {"invited", "opened", "consented", "submitted", "flagged"}
ANSWERED = {"submitted", "flagged"}
OPEN = {"invited", "opened", "consented"}
DEADLINE_DAYS = 7
MAX_REPLACEMENTS = 2


def _name(referee: Referee) -> str:
    return unseal(referee.tenant_id, referee.name_enc)


async def referees_of(session: AsyncSession, check_id: str) -> list[Referee]:
    return list(
        (await session.scalars(select(Referee).where(Referee.check_id == check_id).order_by(Referee.created_at))).all()
    )


async def add_referees(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    request_id: str,
    items: list[RefereeIn],
) -> list[Referee]:
    await providers.require_checks(session, settings, ["reference"])
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    request = await session.get(VerificationRequest, request_id)
    if request is None or subject is None or request.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    check = await session.scalar(
        select(Check).where(Check.request_id == request.id, Check.type == "reference").with_for_update()
    )
    if check is None or CheckStatus(check.status) not in {CheckStatus.AWAITING_INPUT, CheckStatus.IN_PROGRESS}:
        raise Problem(409, "check-not-ready", "The check is not ready for this")
    consent = check_service.require_consent(
        await session.get(CheckConsent, check.consent_id) if check.consent_id else None
    )
    existing = await referees_of(session, check.id)
    live = [r for r in existing if r.status in LIVE]
    replacements = sum(1 for r in existing if r.replaces_id)
    user = await platform.get_user(principal.sub)
    own = {
        h
        for h in (
            request.candidate_contact_hmac,
            subject.mobile_hmac,
            contact_hmac(user.phone) if user.phone else None,
            contact_hmac(user.email) if user.email else None,
        )
        if h
    }
    prepared: list[tuple[RefereeIn, tuple[str, str], str]] = []
    for item in items:
        found = normalize_contact(item.contact)
        if found is None:
            raise Problem(422, "invalid-contact", "The contact is not valid")
        digest = hmac_of(found[0], found[1])
        if digest in own:
            raise Problem(422, "referee-is-candidate", "A referee cannot be the candidate")
        if any(r.contact_hmac == digest for r in existing) or any(p[2] == digest for p in prepared):
            raise Problem(422, "validation-error", "This referee was already added")
        prepared.append((item, found, digest))
    bounced = [r for r in existing if r.status in {"bounced", "expired", "declined"}]
    is_replacement = bool(existing)
    if is_replacement and replacements + len(prepared) > MAX_REPLACEMENTS and len(live) + len(prepared) > 5:
        raise Problem(422, "replacement-limit", "At most 2 replacement referees are allowed")
    total = len(live) + len(prepared)
    if total > 5 or (not existing and total < 2):
        raise Problem(422, "reference-limit", "Between 2 and 5 referees are required", count=total)
    if (
        check.params.get("require_manager")
        and not any(i.relationship == "manager" for i, _, _ in prepared)
        and not any(r.relationship == "manager" for r in live)
    ):
        raise Problem(422, "manager-required", "At least one manager referee is required")
    now = clock.now()
    org_name = None if request.tenant_id == "personal" else (await platform.org_profile(request.tenant_id)).get("name")
    created: list[Referee] = []
    for item, (kind, value), digest in prepared:
        token = new_token()
        stale = bounced.pop(0) if is_replacement and bounced else None
        referee = Referee(
            id=new_id("ref"),
            tenant_id=request.tenant_id,
            request_id=request.id,
            check_id=check.id,
            name_enc=seal(request.tenant_id, item.name),
            relationship=item.relationship,
            company=item.company,
            period=item.period,
            contact_enc=seal(request.tenant_id, value),
            contact_hmac=digest,
            channel="sms" if kind == "mobile" else "email",
            token_hash=hash_token(token),
            token_expires_at=now + timedelta(days=DEADLINE_DAYS),
            status="invited",
            replaces_id=stale.id if stale else None,
            last_sent_at=now,
        )
        session.add(referee)
        referee.message_id = await send_invite(platform, settings, referee, kind, value, token, request, org_name)
        created.append(referee)
    await session.flush()
    if CheckStatus(check.status) is CheckStatus.AWAITING_INPUT and len(live) + len(created) >= int(
        check.params.get("min_referees", 2)
    ):
        lifecycle.set_check_status(check, CheckStatus.QUEUED)
        lifecycle.set_check_status(check, CheckStatus.IN_PROGRESS)
        check.started_at = now
        check.params = {**check.params, "deadline_at": (now + timedelta(days=DEADLINE_DAYS)).isoformat()}
        check.inputs_complete = True
        from tik_api.services.results import meter

        await meter(session, platform, check, request)
    audit(
        session,
        tenant_id=request.tenant_id,
        actor=principal.sub,
        agent=principal.agent,
        action="referees.add",
        target=check.id,
        details={"count": len(created)},
    )
    _ = consent
    return created


async def send_invite(
    platform: Platform,
    settings: Settings,
    referee: Referee,
    kind: str,
    value: str,
    token: str,
    request: VerificationRequest,
    org_name: Any,
) -> str | None:
    link = messaging.portal_link(settings, f"/r/{token}", lang=request.locale)
    who = request.candidate_name or ""
    where = f" برای «{org_name}»" if org_name else ""
    where_en = f" for “{org_name}”" if org_name else ""
    return await messaging.send_to_contact(
        platform,
        kind=kind,
        value=value,
        channel=referee.channel,
        link=link,
        lang=request.locale,
        subject_fa=f"{who} شما را به‌عنوان معرف معرفی کرده است",
        subject_en=f"{who} named you as a reference",
        email_body_fa=f"«{who}» شما را به‌عنوان معرف معرفی کرده{where}. جواب دادن حدود ۵ دقیقه طول می‌کشد. اگر نخواهید جواب بدهید، در همین لینک بگویید؛ برای ایشان پیامدی ندارد.",
        email_body_en=f"“{who}” named you as a reference{where_en}. It takes about 5 minutes and you can decline from the same link; declining has no consequence for them.",
        org_id=None,
        key=f"ref:{referee.id}:{hash_token(token)[:12]}",  # a new link is a new message
    )


async def resolve_referee(session: AsyncSession, token: str, *, for_update: bool = False) -> Referee:
    stmt = select(Referee).where(Referee.token_hash == hash_token(token))
    referee = await session.scalar(stmt.with_for_update() if for_update else stmt)
    if (
        referee is None
        or referee.status not in {"invited", "opened", "consented"}
        or not referee.token_expires_at
        or referee.token_expires_at < clock.now()
    ):
        raise Problem(410, "token-invalid", "Invalid or expired link")
    check = await session.get(Check, referee.check_id)
    if check is None or CheckStatus(check.status) in {
        CheckStatus.CANCELLED,
        CheckStatus.COMPLETED,
        CheckStatus.EXPIRED,
    }:
        raise Problem(410, "token-invalid", "Invalid or expired link")
    consent = await session.get(CheckConsent, check.consent_id) if check.consent_id else None
    if consent is None or consent.revoked_at is not None:
        raise Problem(410, "token-invalid", "Invalid or expired link")  # the candidate withdrew consent
    return referee


async def questionnaire_for(
    session: AsyncSession, referee: Referee, request: VerificationRequest, lang: str
) -> QuestionnaireTemplate:
    family = questionnaires.family_for(referee.relationship, request.role_title)
    for candidate_lang in (lang, "fa"):
        row = await session.scalar(
            select(QuestionnaireTemplate)
            .where(
                QuestionnaireTemplate.role_family == family,
                QuestionnaireTemplate.lang == candidate_lang,
                QuestionnaireTemplate.status == "active",
            )
            .order_by(QuestionnaireTemplate.version.desc())
            .limit(1)
        )
        if row is not None:
            return row
    raise Problem(500, "not-found", "No questionnaire")  # pragma: no cover


async def open_referee(session: AsyncSession, platform: Platform, token: str, lang: str) -> dict[str, Any]:
    from tik_api.services.consents import current_texts

    referee = await resolve_referee(session, token, for_update=True)
    request = await session.get(VerificationRequest, referee.request_id)
    assert request is not None
    if referee.status == "invited":
        ensure_transition(REFERENCE_TRANSITIONS, ReferenceStatus.INVITED, ReferenceStatus.OPENED)
        referee.status, referee.opened_at = "opened", clock.now()
    org_name = None if request.tenant_id == "personal" else (await platform.org_profile(request.tenant_id)).get("name")
    template = await questionnaire_for(session, referee, request, lang)
    texts = await current_texts(session, ["referee"], lang)
    draft = json.loads(unseal(referee.tenant_id, referee.draft_enc)) if referee.draft_enc else {}
    contact = unseal(referee.tenant_id, referee.contact_enc) if referee.contact_enc else ""
    return {
        "reference_id": referee.id,
        "status": referee.status,
        "candidate_name": request.candidate_name,
        "organization": org_name,
        "readers": "organization" if org_name else "candidate_wallet_summary",
        "relationship": referee.relationship,
        "contact_masked": messaging.mask_contact("email" if "@" in contact else "mobile", contact) if contact else None,
        "questionnaire": {
            "id": template.id,
            "version": template.version,
            "lang": template.lang,
            "questions": template.questions,
        },
        "consent": {
            "version": texts["referee"].version,
            "body": texts["referee"].body,
            "hash": texts["referee"].body_hash,
        },
        "draft": draft,
        "expires_at": referee.token_expires_at,
        "official_domain": "tik.resana.ai",
    }


def referee_binding(referee: Referee) -> str:
    return stepup.binding("referee", referee.token_hash)


async def start_referee_otp(session: AsyncSession, platform: Platform, token: str, lang: str) -> Any:
    referee = await resolve_referee(session, token)
    if not referee.contact_enc:
        raise Problem(410, "token-invalid", "Invalid or expired link")
    return await stepup.start(
        platform,
        purpose="referee",
        destination=unseal(referee.tenant_id, referee.contact_enc),
        bound_to=referee_binding(referee),
        locale=lang,
    )


async def save_draft(
    session: AsyncSession, platform: Platform, token: str, answers: dict[str, Any], step_up: str | None
) -> None:
    referee = await resolve_referee(session, token, for_update=True)
    await stepup.require_token(platform, step_up, purpose="referee", bound_to=referee_binding(referee))
    referee.draft_enc = seal(referee.tenant_id, json.dumps(answers, ensure_ascii=False))


async def decline_referee(session: AsyncSession, platform: Platform, token: str) -> Referee:
    """«نمی‌خواهم پاسخ دهم»: recorded as «not answered», with no consequence for the candidate."""
    referee = await resolve_referee(session, token, for_update=True)
    ensure_transition(REFERENCE_TRANSITIONS, ReferenceStatus(referee.status), ReferenceStatus.DECLINED)
    referee.status, referee.declined_at, referee.token_hash = "declined", clock.now(), None
    referee.contact_purge_at = clock.now()
    referee.draft_enc = None
    check = await session.get(Check, referee.check_id, with_for_update=True)
    assert check is not None
    await after_progress(session, platform, check)
    return referee


async def submit_referee(
    session: AsyncSession,
    platform: Platform,
    token: str,
    *,
    answers: dict[str, Any],
    consent: bool,
    share_summary_consent: bool,
    device_id: str | None,
    step_up: str | None,
    lang: str,
) -> Referee:
    referee = await resolve_referee(session, token, for_update=True)
    if not consent:
        raise Problem(422, "validation-error", "The referee's consent is required")
    await stepup.require_token(platform, step_up, purpose="referee", bound_to=referee_binding(referee))
    request = await session.get(VerificationRequest, referee.request_id)
    check = await session.get(Check, referee.check_id, with_for_update=True)
    assert request is not None
    assert check is not None
    template = await questionnaire_for(session, referee, request, lang)
    bad = questionnaires.validate_answers(template.questions, answers)
    if bad:
        raise Problem(422, "validation-error", "Some answers are missing or invalid", questions=bad)
    now = clock.now()
    start = referee.opened_at or now
    duration = max(0, int((now - start).total_seconds()))
    device = hmac_of("device", device_id) if device_id else None
    free = questionnaires.free_text_of(template.questions, answers)
    red = redaction.redact(free, lang=request.locale)
    redacted_answers = {
        q["id"]: (
            redaction.redact(str(answers[q["id"]]), lang=request.locale).text
            if q["kind"] == "text" and answers.get(q["id"])
            else answers.get(q["id"])
        )
        for q in template.questions
    }
    candidate_devices = []
    consent_row = await session.get(CheckConsent, check.consent_id) if check.consent_id else None
    if consent_row and consent_row.snapshot.get("device"):
        candidate_devices.append(str(consent_row.snapshot["device"]))
    others = [r for r in await referees_of(session, check.id) if r.id != referee.id]
    contact = unseal(referee.tenant_id, referee.contact_enc) if referee.contact_enc else ""
    flags = fraud.flags_for(
        device_hmac=device,
        candidate_device_hmacs=candidate_devices,
        other_device_hmacs=[r.first_opened_device_hmac for r in others if r.first_opened_device_hmac],
        duration_seconds=duration,
        free_text="",
        other_free_texts=[],
        contact_email=contact if "@" in contact else None,
    )
    referee.first_opened_device_hmac = device
    response = ReferenceResponse(
        id=new_id("rsp"),
        tenant_id=referee.tenant_id,
        reference_id=referee.id,
        template_id=template.id,
        answers_enc=seal(referee.tenant_id, json.dumps(answers, ensure_ascii=False)),
        redacted_enc=seal(referee.tenant_id, json.dumps(redacted_answers, ensure_ascii=False)),
        redaction={"by": "rules", "categories": list(red.categories), "worker": "pending"},
        share_summary_consent=share_summary_consent,
        submitted_at=now,
        device_hmac=device,
        duration_seconds=duration,
        retention_until=request.retention_until,
    )
    session.add(response)
    referee.status, referee.consented_at, referee.completed_at = "submitted", referee.consented_at or now, now
    referee.token_hash, referee.draft_enc = None, None
    referee.contact_purge_at = now + timedelta(days=30)
    referee.fraud_flags = flags
    if flags:
        referee.status = "flagged"
        session.add(
            check_service.new_ops_task(
                "fraud_review",
                check=check,
                tenant_id=referee.tenant_id,
                context={"referee_id": referee.id, "flags": flags},
            )
        )
    await after_progress(session, platform, check)
    audit(
        session,
        tenant_id=referee.tenant_id,
        actor="referee",
        action="reference.submit",
        target=referee.id,
        details={"flags": len(flags)},
    )
    return referee


async def after_progress(session: AsyncSession, platform: Platform, check: Check) -> None:
    """Emit progress; close the check when everyone answered or the time is up."""
    request = await session.get(VerificationRequest, check.request_id)
    assert request is not None
    done, total = await reports.reference_progress(session, check)
    first = (await referees_of(session, check.id))[:1]
    emit(
        session,
        "tik.reference.completed",
        request.id,
        {
            "reference_id": first[0].id if first else check.id,
            "request_id": request.id,
            "tenant_id": request.tenant_id,
            "external_ref": request.external_ref,
            "completed_count": done,
            "total_count": total,
        },
        request.tenant_id,
    )
    await maybe_close(session, platform, check, request)


async def maybe_close(
    session: AsyncSession,
    platform: Platform,
    check: Check,
    request: VerificationRequest,
    *,
    now: datetime | None = None,
) -> bool:
    from tik_api.services.results import complete_check

    if CheckStatus(check.status) is not CheckStatus.IN_PROGRESS:
        return False
    moment = now or clock.now()
    referees = await referees_of(session, check.id)
    deadline = datetime.fromisoformat(check.params["deadline_at"]) if check.params.get("deadline_at") else None
    pending = [r for r in referees if r.status in OPEN]
    if pending and not (deadline and moment >= deadline):
        return False
    for referee in pending:  # the time is up: «x of y answered»
        referee.status, referee.token_hash, referee.contact_purge_at = "expired", None, moment
    done = [r for r in referees if r.status in ANSWERED]
    if done:
        await complete_check(
            session,
            platform,
            check,
            request,
            result="verified",
            method="manual",
            assurance="self_declared",
            source="referees",
            environment="sandbox" if request.test_mode else "production",
        )
    else:
        await complete_check(
            session,
            platform,
            check,
            request,
            result="unable_to_verify",
            method="manual",
            assurance="self_declared",
            source="referees",
            reason_code="no_responses",
            environment="sandbox" if request.test_mode else "production",
        )
    return True


# --- the worker's side --------------------------------------------------------------------------


async def pending_work(session: AsyncSession, limit: int = 20) -> list[dict[str, Any]]:
    rows = (
        await session.scalars(
            select(ReferenceResponse)
            .where(ReferenceResponse.redaction["worker"].astext == "pending")
            .order_by(ReferenceResponse.submitted_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()
    out: list[dict[str, Any]] = []
    for response in rows:
        referee = await session.get(Referee, response.reference_id)
        template = await session.get(QuestionnaireTemplate, response.template_id)
        if referee is None or template is None:  # pragma: no cover
            continue
        check = await session.get(Check, referee.check_id)
        consent = await session.get(CheckConsent, check.consent_id) if check and check.consent_id else None
        if consent is None or consent.revoked_at is not None:
            response.redaction = {**response.redaction, "worker": "done"}  # withdrawn: nothing to process
            continue
        answers = json.loads(unseal(response.tenant_id, response.answers_enc))
        others = [r for r in await referees_of(session, referee.check_id) if r.id != referee.id]
        other_texts: list[str] = []
        for other in others:
            other_response = await session.scalar(
                select(ReferenceResponse).where(ReferenceResponse.reference_id == other.id)
            )
            if other_response is not None:
                other_answers = json.loads(unseal(other_response.tenant_id, other_response.answers_enc))
                other_texts.append(questionnaires.free_text_of(template.questions, other_answers))
        contact = unseal(referee.tenant_id, referee.contact_enc) if referee.contact_enc else None
        out.append(
            {
                "reference_id": referee.id,
                "check_id": referee.check_id,
                "request_id": referee.request_id,
                "status": referee.status,
                "lang": template.lang,
                "questions": template.questions,
                "answers": answers,
                "device_hmac": response.device_hmac,
                "duration_seconds": response.duration_seconds,
                "candidate_device_hmacs": [str(consent.snapshot["device"])] if consent.snapshot.get("device") else [],
                "other_device_hmacs": [r.first_opened_device_hmac for r in others if r.first_opened_device_hmac],
                "other_free_texts": other_texts,
                "contact_email": contact if contact and "@" in contact else None,
                "relationship": referee.relationship,
                "share_summary_consent": response.share_summary_consent,
            }
        )
    return out


async def apply_reference_result(session: AsyncSession, reference_id: str, body: ReferenceSummaryIn) -> Referee:
    """The worker's redaction and fraud flags for one reference (``POST /internal/v1/references/{id}/summary``)."""
    referee = await session.get(Referee, reference_id, with_for_update=True)
    response = await session.scalar(select(ReferenceResponse).where(ReferenceResponse.reference_id == reference_id))
    if referee is None or response is None:
        raise Problem(404, "not-found", "Not found")
    if body.redacted_answers is not None:
        merged = json.loads(unseal(response.tenant_id, response.redacted_enc or seal(response.tenant_id, "{}")))
        for key, value in body.redacted_answers.items():
            if isinstance(value, str) and isinstance(merged.get(key), str):
                # a model may only remove more: never put back what the rules took out
                merged[key] = value if value.count("[") >= str(merged[key]).count("[") else merged[key]
            else:
                merged[key] = value
        response.redacted_enc = seal(response.tenant_id, json.dumps(merged, ensure_ascii=False))
    response.redaction = {**response.redaction, **body.redaction, "worker": "done"}
    new_flags = [f for f in body.fraud_flags if f not in referee.fraud_flags]
    if new_flags:
        referee.fraud_flags = [*referee.fraud_flags, *new_flags]
        if referee.status == "submitted":
            ensure_transition(REFERENCE_TRANSITIONS, ReferenceStatus.SUBMITTED, ReferenceStatus.FLAGGED)
            referee.status = "flagged"
            check = await session.get(Check, referee.check_id)
            session.add(
                check_service.new_ops_task(
                    "fraud_review",
                    check=check,
                    tenant_id=referee.tenant_id,
                    context={"referee_id": referee.id, "flags": new_flags},
                )
            )
    return referee


async def apply_check_summary(
    session: AsyncSession, platform: Platform, check_id: str, body: ReferenceSummaryIn
) -> ReferenceSummary:
    """The AI summary of a whole reference check: every sentence cites a referee and a question."""
    check = await session.get(Check, check_id, with_for_update=True)
    if check is None or check.type != "reference":
        raise Problem(404, "not-found", "Not found")
    request = await session.get(VerificationRequest, check.request_id)
    assert request is not None
    referees = {r.id: r for r in await referees_of(session, check.id)}
    valid: list[dict[str, Any]] = []
    dropped = 0
    for point in body.points:
        if await _citations_valid(session, referees, point):
            shareable = True
            for citation in point.citations:
                shareable = shareable and await _shares_summary(session, citation["referee"])
            valid.append({"text": point.text.strip(), "citations": point.citations, "shareable": shareable})
        else:
            dropped += 1
    version = (
        int(
            await session.scalar(
                select(func.max(ReferenceSummary.version)).where(ReferenceSummary.check_id == check.id)
            )
            or 0
        )
        + 1
    )
    done, total = await reports.reference_progress(session, check)
    ready = body.summary_ready and bool(valid) and dropped == 0
    summary = ReferenceSummary(
        id=new_id("sum"),
        tenant_id=check.tenant_id,
        check_id=check.id,
        request_id=request.id,
        version=version,
        status="ready" if ready else "not_ready",
        generated_by=body.generated_by,
        prompt_version=body.prompt_version,
        points=valid if ready else [],
        completed_count=done,
        total_count=total,
    )
    session.add(summary)
    await session.flush()
    latest = await reports.latest_report(session, request.id)
    if latest is not None and ready:
        await reports.create_version(session, request, "summary_added")
    if ready and request.tenant_id == "personal" and CheckStatus(check.status) is CheckStatus.COMPLETED:
        await wallet.issue_from_check(session, check)
    return summary


async def _citations_valid(session: AsyncSession, referees: dict[str, Referee], point: ReferencePointIn) -> bool:
    for citation in point.citations:
        referee = referees.get(citation.get("referee", ""))
        if referee is None or referee.status not in ANSWERED:
            return False
        response = await session.scalar(select(ReferenceResponse).where(ReferenceResponse.reference_id == referee.id))
        if response is None:
            return False
        answers = json.loads(unseal(response.tenant_id, response.answers_enc))
        if answers.get(citation.get("question", "")) in (None, ""):
            return False
    return True


async def _shares_summary(session: AsyncSession, referee_id: str) -> bool:
    response = await session.scalar(select(ReferenceResponse).where(ReferenceResponse.reference_id == referee_id))
    return bool(response and response.share_summary_consent)


async def employer_view(session: AsyncSession, check: Check) -> list[dict[str, Any]]:
    """The referees' redacted answers with their questions: for the requesting employer only."""
    out: list[dict[str, Any]] = []
    for referee in await referees_of(session, check.id):
        item: dict[str, Any] = {
            "id": referee.id,
            "name": _name(referee),
            "relationship": referee.relationship,
            "company": referee.company,
            "status": referee.status,
            "flags": referee.fraud_flags if referee.status in {"flagged", "excluded"} else [],
        }
        if referee.status in {"submitted", "flagged"}:
            response = await session.scalar(
                select(ReferenceResponse).where(ReferenceResponse.reference_id == referee.id)
            )
            template = await session.get(QuestionnaireTemplate, response.template_id) if response else None
            if response is not None and template is not None and response.redacted_enc:
                answers = json.loads(unseal(response.tenant_id, response.redacted_enc))
                item["answers"] = [
                    {"question_id": q["id"], "question": q["text"], "kind": q["kind"], "answer": answers.get(q["id"])}
                    for q in template.questions
                    if answers.get(q["id"]) not in (None, "")
                ]
        out.append(item)
    return out


_ = OpsTask


async def summaries_due(session: AsyncSession, limit: int = 20) -> list[dict[str, Any]]:
    """Reference checks whose referees were all processed by the worker and that still lack a ready
    summary (retried every 15 minutes, at most five times)."""
    now = clock.now()
    due: list[dict[str, Any]] = []
    checks = (
        await session.scalars(
            select(Check)
            .where(Check.type == "reference", Check.status.in_(("in_progress", "completed", "disputed")))
            .order_by(Check.created_at.desc())
            .limit(200)
        )
    ).all()
    for check in checks:
        referees = await referees_of(session, check.id)
        answered = [r for r in referees if r.status in ANSWERED]
        if not answered:
            continue
        responses = [
            await session.scalar(select(ReferenceResponse).where(ReferenceResponse.reference_id == r.id))
            for r in answered
        ]
        if any(r is None or r.redaction.get("worker") != "done" for r in responses):
            continue
        if check.status == "in_progress" and any(r.status in OPEN for r in referees):
            continue  # wait until everyone answered or the time is up: one summary of all of them
        summaries = (
            await session.scalars(
                select(ReferenceSummary)
                .where(ReferenceSummary.check_id == check.id)
                .order_by(ReferenceSummary.version.desc())
            )
        ).all()
        if summaries and summaries[0].status == "ready" and summaries[0].completed_count == len(answered):
            continue
        if (
            summaries
            and (len(summaries) >= 5 or now - summaries[0].created_at < timedelta(minutes=15))
            and summaries[0].completed_count == len(answered)
        ):
            continue
        request = await session.get(VerificationRequest, check.request_id)
        due.append(
            {
                "check_id": check.id,
                "request_id": check.request_id,
                "role_title": request.role_title if request else None,
            }
        )
        if len(due) >= limit:
            break
    return due
