"""The candidate's side: the invite, consent, inputs, referees, disputes and their own copy of a report.

These routes are used from tik-portal. A link token proves which request it is about; the signed-in
Resana account proves who is acting, and consent and sharing also need a fresh one-time code.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, Response, UploadFile, status
from sqlalchemy import select

from tik_api.deps import PersonalDB, PlatformDep, SystemDB
from tik_api.domain.tokens import hash_token
from tik_api.errors import Problem, problem_responses
from tik_api.models.core import Check, CheckConsent, Subject, Upload, VerificationRequest
from tik_api.models.outcomes import CandidateNotice, Dispute, Report
from tik_api.models.people import Referee
from tik_api.ratelimit import check as rate_check
from tik_api.ratelimit import ip_hash
from tik_api.schemas.checks import (
    CheckInputsIn,
    ConfirmOtpIn,
    ConsentIn,
    ConsentOut,
    DeclineIn,
    DisputeIn,
    EvidenceIn,
    FulfillIn,
    InputsOut,
    NoticeResponseIn,
    OtpChallengeOut,
    RefereePatch,
    RefereesIn,
    StepUpStart,
    StepUpToken,
    StepUpVerify,
    UploadOut,
)
from tik_api.security import Principal, require_person
from tik_api.services import (
    checks as check_service,
)
from tik_api.services import (
    consents,
    disputes,
    references,
    report_access,
    reports,
    selfchecks,
    stepup,
    wallet,
)
from tik_api.services.common import audit, normalize_contact, seal, unseal
from tik_api.services.subjects import ensure_subject
from tik_api.settings import get_settings

router = APIRouter(tags=["candidate"])
Checks = Annotated[Principal, Depends(require_person("tik.checks:write"))]
ConsentsW = Annotated[Principal, Depends(require_person("tik.consents:write"))]
Me = Annotated[Principal, Depends(require_person("tik.requests:read"))]


# --- the invite (a link token, no account yet) ------------------------------------------------------


@router.get(
    "/candidate-invites/{token}",
    summary="The organisation, the checks and the consent text of each",
    responses=problem_responses(410),
)
async def get_invite(
    token: str,
    session: SystemDB,
    platform: PlatformDep,
    http: Request,
    response: Response,
    lang: Annotated[str, Query(pattern="^(fa|en)$")] = "fa",
) -> dict[str, Any]:
    await rate_check(http, response, "portal_token", hash_token(token)[:24])
    return await consents.open_invite(session, platform, token, lang)


@router.post(
    "/candidate-invites/{token}/decline", summary="Decline the whole request", responses=problem_responses(410)
)
async def decline_invite(token: str, session: SystemDB, http: Request, response: Response) -> dict[str, str]:
    await rate_check(http, response, "portal_token", hash_token(token)[:24])
    request = await consents.decline_invite(session, token)
    return {"status": request.status}


# --- step-up -------------------------------------------------------------------------------------------


@router.post("/step-up/challenges", status_code=201, summary="Send a one-time code bound to an action")
async def start_step_up(
    body: StepUpStart, principal: Me, session: SystemDB, platform: PlatformDep, http: Request, response: Response
) -> OtpChallengeOut:
    from tik_api.services import shares as share_service

    await rate_check(http, response, "user_write", principal.sub)
    purpose = body.purpose
    if purpose == "consent" and body.invite_token:
        invite, request = await consents.resolve_invite(session, body.invite_token)
        checks, declined = await consents.decision_scope(session, request.id, body.check_ids, body.decline_check_ids)
        texts = await consents.current_texts(session, [c.type for c in checks], body.lang)
        bound = consents.consent_binding(request.id, checks, texts, declined)
        destination = stepup.invite_destination(invite.tenant_id, invite.contact_enc)  # the contact the invite went to
    elif purpose == "consent" and body.self_check_type:
        texts = await consents.current_texts(session, [body.self_check_type], body.lang)
        bound = selfchecks.self_consent_binding(body.self_check_type, texts[body.self_check_type].body_hash)
        destination = await stepup.account_destination(platform, principal)
    elif purpose == "consent_revoke" and body.consent_id:
        consent = await session.get(CheckConsent, body.consent_id)
        subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
        if consent is None or subject is None or consent.subject_id != subject.id:
            raise Problem(404, "not-found", "Not found")
        bound, destination = (
            stepup.binding("consent_revoke", consent.id),
            await stepup.account_destination(platform, principal),
        )
    elif purpose == "share" and body.check_id and body.credential_id and body.invite_token:
        if "tik.checks:write" not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope="tik.checks:write")
        if not principal.is_human:
            raise Problem(403, "human-action-required", "A person must do this", requires_human=True)
        bound = await selfchecks.reuse_binding(
            session,
            principal,
            invite_token=body.invite_token,
            check_id=body.check_id,
            credential_id=body.credential_id,
        )
        destination = await stepup.account_destination(platform, principal)
    elif purpose == "share" and body.share_id:
        from tik_api.models.wallet import Share

        share = await session.get(Share, body.share_id)
        if share is None or share.user_id != principal.sub:
            raise Problem(404, "not-found", "Not found")
        days = max(1, round((share.expires_at - share.created_at).total_seconds() / 86400))
        bound = share_service.share_binding(share.credential_ids, share.disclosed_fields, share.audience, days)
        destination = await stepup.account_destination(platform, principal)
    elif purpose == "share" and body.share:
        from tik_api.schemas.wallet import ShareCreate

        draft = ShareCreate.model_validate(body.share)
        prefs = await share_service.user_settings(session, principal.sub)
        credentials, fields = await share_service.resolve_selection(session, principal.sub, draft)
        days = draft.expires_in_days or prefs.default_share_expiry_days
        bound = share_service.share_binding(
            [c.id for c in credentials], fields, draft.audience.model_dump(exclude_none=True), days
        )
        destination = await stepup.account_destination(platform, principal)
    elif purpose == "export" and body.credential_id:
        bound, destination = (
            stepup.binding("export", body.credential_id),
            await stepup.account_destination(platform, principal),
        )
    elif purpose == "degree_authorization" and body.check_id:
        check, _request, _consent = await check_service.owned_check(session, principal, body.check_id)
        scope = body.degree or {}
        digest = check_service.degree_digest(
            list(scope.get("file_ids", [])), str(scope.get("university", "")), scope.get("degree_number")
        )
        bound, destination = (
            stepup.binding("degree_authorization", check.id, digest),
            await stepup.account_destination(platform, principal),
        )
    else:
        raise Problem(422, "validation-error", "The step-up request does not say what it is for")
    await rate_check(http, response, "otp_send", hash_token(destination)[:24], slug="otp-rate-limited")
    challenge = await stepup.start(platform, purpose=purpose, destination=destination, bound_to=bound, locale=body.lang)
    return OtpChallengeOut(
        challenge_id=challenge.id, destination_masked=challenge.destination_masked, expires_at=challenge.expires_at
    )


@router.post(
    "/step-up/challenges/{challenge_id}/verify", summary="Check the code; the answer is the proof for the action"
)
async def verify_step_up(
    challenge_id: str, body: StepUpVerify, principal: Me, platform: PlatformDep, http: Request, response: Response
) -> StepUpToken:
    await rate_check(http, response, "user_write", principal.sub)
    return StepUpToken(step_up_token=await stepup.verify(platform, otp_id=challenge_id, code=body.code))


# --- consent -------------------------------------------------------------------------------------------


@router.post(
    "/consents/declines",
    summary="Decline only the selected checks with a code, without consenting to any checks",
    responses=problem_responses(401, 409, 410),
)
async def decline_checks(
    body: DeclineIn, principal: ConsentsW, session: SystemDB, platform: PlatformDep, http: Request, response: Response
) -> dict[str, str]:
    await rate_check(http, response, "portal_token", hash_token(body.invite_token)[:24])
    request = await consents.decline_checks(session, platform, principal, body.invite_token, body.decline_check_ids)
    return {"status": request.status}


@router.post(
    "/consents",
    status_code=201,
    summary="Consent to the chosen checks of a request (needs a step-up code)",
    responses=problem_responses(401, 410),
)
async def create_consent(
    body: ConsentIn, principal: ConsentsW, session: SystemDB, platform: PlatformDep, http: Request, response: Response
) -> ConsentOut:
    from tik_api.services.common import hmac_of

    await rate_check(http, response, "portal_token", hash_token(body.invite_token)[:24])
    device = hmac_of("device", body.device_id) if body.device_id else None
    consent = await consents.grant_consent(
        session,
        platform,
        get_settings(),
        principal,
        invite_token=body.invite_token,
        check_ids=body.check_ids,
        decline_check_ids=body.decline_check_ids,
        lang=body.lang,
        device_hmac=device,
    )
    return ConsentOut.model_validate(consent)


@router.delete(
    "/consents/{consent_id}",
    summary="Withdraw a consent: running checks stop, shares end, access is cut",
    responses=problem_responses(401),
)
async def revoke_consent(consent_id: str, principal: ConsentsW, session: SystemDB, platform: PlatformDep) -> ConsentOut:
    consent = await consents.revoke_consent(session, platform, principal, consent_id)
    return ConsentOut.model_validate(consent)


@router.get("/consents", summary="My consents")
async def list_consents(principal: Me, session: SystemDB) -> dict[str, list[dict[str, Any]]]:
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    if subject is None:
        return {"items": []}
    rows = (
        await session.scalars(
            select(CheckConsent).where(CheckConsent.subject_id == subject.id).order_by(CheckConsent.granted_at.desc())
        )
    ).all()
    return {
        "items": [
            {
                "id": c.id,
                "request_id": c.request_id,
                "check_ids": c.check_ids,
                "granted_at": c.granted_at,
                "revoked_at": c.revoked_at,
                "organization": c.snapshot.get("organization"),
                "texts": c.consent_text_versions,
                "self_initiated": bool(c.snapshot.get("self_initiated")),
            }
            for c in rows
        ]
    }


# --- my requests and reports ----------------------------------------------------------------------------


@router.get("/me/requests", summary="Requests that reached me, and where they stand")
async def my_requests(principal: Me, session: SystemDB, platform: PlatformDep) -> dict[str, list[dict[str, Any]]]:
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    items: list[dict[str, Any]] = []
    if subject is None:
        return {"items": items}
    rows = (
        await session.scalars(
            select(VerificationRequest)
            .where(VerificationRequest.subject_id == subject.id)
            .order_by(VerificationRequest.created_at.desc())
            .limit(100)
        )
    ).all()
    names: dict[str, str | None] = {}
    by_request: dict[str, tuple[list[Check], list[CandidateNotice]]] = {r.id: ([], []) for r in rows}
    for check in await session.scalars(
        select(Check).where(Check.request_id.in_(list(by_request))).order_by(Check.created_at)
    ):
        by_request[check.request_id][0].append(check)
    for notice in await session.scalars(
        select(CandidateNotice).where(CandidateNotice.request_id.in_(list(by_request)))
    ):
        by_request[notice.request_id][1].append(notice)
    for request in rows:
        if request.tenant_id not in names and request.tenant_id != "personal":
            names[request.tenant_id] = str((await platform.org_profile(request.tenant_id)).get("name") or "")
        checks, notices = by_request[request.id]
        items.append(
            {
                "id": request.id,
                "organization": names.get(request.tenant_id),
                "self_initiated": request.tenant_id == "personal",
                "status": request.status,
                "purpose": request.purpose,
                "role_title": request.role_title,
                "created_at": request.created_at,
                "has_report": request.status in {"report_ready", "delivered"},
                "checks": [
                    {
                        "id": c.id,
                        "type": c.type,
                        "status": c.status,
                        "result": c.result,
                        "assurance_level": c.assurance_level,
                        "environment": c.environment,
                        "consent_id": c.consent_id,
                    }
                    for c in checks
                ],
                "notices": [
                    {"id": n.id, "status": n.status, "response_due_at": n.response_due_at, "check_ids": n.check_ids}
                    for n in notices
                ],
            }
        )
    return {"items": items}


@router.get(
    "/me/requests/{request_id}/report", summary="My copy of a report: everything but the referees' answers and summary"
)
async def my_report(request_id: str, principal: Me, session: SystemDB, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    request = await session.get(VerificationRequest, request_id)
    if subject is None or request is None or request.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    report = await session.scalar(
        select(Report).where(Report.request_id == request.id).order_by(Report.version.desc()).limit(1)
    )
    if report is None:
        raise Problem(409, "report-not-ready", "The final report is not ready yet")
    audit(session, tenant_id=request.tenant_id, actor=principal.sub, action="report.open_candidate", target=report.id)
    view = report_access.report_view(report, await reports.subject_names(session, request), candidate=True)
    await report_access.overlay_live_state(session, view)
    return view


# --- inputs of a check ---------------------------------------------------------------------------------


@router.post(
    "/checks/{check_id}/inputs",
    summary="Details and documents of a check (the consent must be active)",
    responses=problem_responses(403, 429),
)
async def submit_inputs(
    check_id: str,
    body: CheckInputsIn,
    principal: Checks,
    session: SystemDB,
    platform: PlatformDep,
    http: Request,
    response: Response,
) -> InputsOut:
    await rate_check(http, response, "identity_ip", ip_hash(http))
    return await check_service.submit_inputs(session, platform, get_settings(), principal, check_id, body)


@router.post(
    "/checks/{check_id}/otp/confirm",
    summary="Confirm the code sent to the mobile (identity) or the work e-mail (employment)",
)
async def confirm_check_otp(
    check_id: str, body: ConfirmOtpIn, principal: Checks, session: SystemDB, platform: PlatformDep
) -> InputsOut:
    check, _request, _consent = await check_service.owned_check(session, principal, check_id)
    if check.type == "identity":
        return await check_service.confirm_identity_otp(
            session, platform, principal, check_id, body.challenge_id, body.code
        )
    return await check_service.confirm_work_email(
        session, platform, get_settings(), principal, check_id, body.challenge_id, body.code
    )


@router.post(
    "/checks/{check_id}/fulfill-with-credential", summary="Share a valid wallet credential instead of a new check"
)
async def fulfill_with_credential(
    check_id: str, body: FulfillIn, principal: Checks, session: SystemDB, platform: PlatformDep
) -> dict[str, Any]:
    check = await selfchecks.fulfill_with_credential(
        session, platform, get_settings(), principal, check_id, body.credential_id, body.fields
    )
    return {
        "check_id": check.id,
        "status": check.status,
        "result": check.result,
        "assurance_level": check.assurance_level,
    }


@router.post(
    "/checks/{check_id}/add-to-wallet",
    status_code=201,
    summary="Keep a verified result of an employer's check in my wallet",
)
async def add_to_wallet(check_id: str, principal: Checks, session: SystemDB) -> dict[str, Any]:
    credential = await selfchecks.add_to_wallet(session, principal, check_id)
    return wallet.view(credential)


# --- referees ---------------------------------------------------------------------------------------------


@router.post(
    "/verification-requests/{request_id}/references",
    status_code=201,
    summary="Add 2 to 5 referees",
    responses=problem_responses(422),
)
async def add_referees(
    request_id: str, body: RefereesIn, principal: Checks, session: SystemDB, platform: PlatformDep
) -> dict[str, list[dict[str, Any]]]:
    created = await references.add_referees(session, platform, get_settings(), principal, request_id, body.referees)
    return {"items": [{"id": r.id, "relationship": r.relationship, "status": r.status} for r in created]}


@router.get(
    "/verification-requests/{request_id}/references", summary="My referees and where each stands (never their answers)"
)
async def my_referees(request_id: str, principal: Checks, session: SystemDB) -> dict[str, Any]:
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    request = await session.get(VerificationRequest, request_id)
    if subject is None or request is None or request.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    rows = (
        await session.scalars(select(Referee).where(Referee.request_id == request.id).order_by(Referee.created_at))
    ).all()
    done = sum(r.status in {"submitted", "flagged"} for r in rows)
    return {
        "items": [
            {
                "id": r.id,
                "name": unseal(r.tenant_id, r.name_enc),
                "relationship": r.relationship,
                "company": r.company,
                "status": "submitted" if r.status == "flagged" else r.status,
            }
            for r in rows
        ],
        "completed_count": done,
        "total_count": len([r for r in rows if r.status not in {"bounced", "declined", "expired"}] or rows),
    }


@router.patch("/references/{reference_id}", summary="Fix a referee's contact (after a bounce) or replace the referee")
async def patch_referee(
    reference_id: str, body: RefereePatch, principal: Checks, session: SystemDB, platform: PlatformDep
) -> dict[str, Any]:
    referee = await session.get(Referee, reference_id, with_for_update=True)
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    request = await session.get(VerificationRequest, referee.request_id) if referee else None
    if referee is None or request is None or subject is None or request.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    if body.replace_with is not None:
        created = await references.add_referees(
            session, platform, get_settings(), principal, request.id, [body.replace_with]
        )
        return {"id": created[0].id, "status": created[0].status, "replaced": referee.id}
    if referee.status not in {"bounced", "invited"} or not body.contact:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    found = normalize_contact(body.contact)
    if found is None:
        raise Problem(422, "invalid-contact", "The contact is not valid")
    from tik_api.domain.statuses import REFERENCE_TRANSITIONS, ReferenceStatus, ensure_transition
    from tik_api.domain.tokens import new_token
    from tik_api.services.common import hmac_of

    if referee.status == "bounced":
        ensure_transition(REFERENCE_TRANSITIONS, ReferenceStatus.BOUNCED, ReferenceStatus.INVITED)
    token = new_token()
    referee.contact_enc, referee.contact_hmac = seal(referee.tenant_id, found[1]), hmac_of(found[0], found[1])
    referee.channel, referee.status, referee.token_hash = (
        "sms" if found[0] == "mobile" else "email",
        "invited",
        hash_token(token),
    )
    from datetime import timedelta

    from tik_api import clock

    referee.token_expires_at = clock.now() + timedelta(days=references.DEADLINE_DAYS)
    org_name = None if request.tenant_id == "personal" else (await platform.org_profile(request.tenant_id)).get("name")
    referee.message_id = await references.send_invite(
        platform, get_settings(), referee, found[0], found[1], token, request, org_name
    )
    return {"id": referee.id, "status": referee.status}


# --- notices and disputes ---------------------------------------------------------------------------------


@router.get("/candidate-notices/{notice_id}", summary="A notice before a negative decision")
async def get_notice(notice_id: str, principal: Me, session: SystemDB, platform: PlatformDep) -> dict[str, Any]:
    notice = await session.get(CandidateNotice, notice_id)
    request = await session.get(VerificationRequest, notice.request_id) if notice else None
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    if notice is None or request is None or subject is None or request.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    return {
        "id": notice.id,
        "request_id": request.id,
        "organization": (await platform.org_profile(request.tenant_id)).get("name"),
        "check_ids": notice.check_ids,
        "sent_at": notice.sent_at,
        "response_due_at": notice.response_due_at,
        "status": notice.status,
        "business_days_left": disputes.days_left(notice),
        "responded": notice.candidate_response_enc is not None,
    }


@router.post(
    "/candidate-notices/{notice_id}/responses",
    status_code=201,
    summary="Explain: the text joins the next report version",
)
async def respond_notice(
    notice_id: str, body: NoticeResponseIn, principal: Checks, session: SystemDB
) -> dict[str, Any]:
    notice, report = await disputes.respond_notice(session, principal, notice_id, body.response)
    return {"notice_id": notice.id, "status": notice.status, "report_version": report.version}


@router.post("/disputes", status_code=201, summary="Dispute the result of a check")
async def create_dispute(
    body: DisputeIn, principal: Checks, session: SystemDB, platform: PlatformDep
) -> dict[str, Any]:
    dispute = await disputes.open_dispute(
        session,
        platform,
        get_settings(),
        principal,
        check_id=body.check_id,
        reason=body.reason,
        evidence=body.evidence_file_ids,
    )
    return {"id": dispute.id, "status": dispute.status, "sla_due_at": dispute.sla_due_at}


@router.get("/disputes/{dispute_id}", summary="A dispute and its decision")
async def get_dispute(dispute_id: str, principal: Me, session: SystemDB) -> dict[str, Any]:
    dispute = await session.get(Dispute, dispute_id)
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    if dispute is None or subject is None or dispute.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    return {
        "id": dispute.id,
        "check_id": dispute.check_id,
        "status": dispute.status,
        "resolution": dispute.resolution,
        "sla_due_at": dispute.sla_due_at,
        "created_at": dispute.created_at,
        "closed_at": dispute.closed_at,
    }


@router.post("/disputes/{dispute_id}/evidence", summary="Add documents to a dispute")
async def add_evidence(dispute_id: str, body: EvidenceIn, principal: Checks, session: SystemDB) -> dict[str, Any]:
    dispute = await session.get(Dispute, dispute_id, with_for_update=True)
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    if dispute is None or subject is None or dispute.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    if dispute.status not in {"open", "under_review"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    check = await session.get(Check, dispute.check_id)
    assert check is not None
    uploads = await check_service.link_uploads(session, principal.sub, body.file_ids, check)
    dispute.evidence_file_ids = [*dispute.evidence_file_ids, *[u.id for u in uploads]]
    return {"id": dispute.id, "evidence_count": len(dispute.evidence_file_ids)}


@router.delete("/disputes/{dispute_id}", status_code=204, summary="Withdraw a dispute")
async def withdraw_dispute(dispute_id: str, principal: Checks, session: SystemDB) -> Response:
    await disputes.withdraw(session, principal, dispute_id)
    return Response(status_code=204)


# --- uploads ---------------------------------------------------------------------------------------------


@router.post(
    "/uploads",
    status_code=201,
    summary="Send a card photo or a document to Core files (scanned, encrypted, deleted on a timer)",
)
async def upload(
    principal: Checks,
    session: PersonalDB,
    platform: PlatformDep,
    http: Request,
    response: Response,
    file: Annotated[UploadFile, File()],
    kind: Annotated[str, Form()] = "document",
) -> UploadOut:
    await rate_check(http, response, "user_write", principal.sub)
    data = await file.read(selfchecks.MAX_UPLOAD + 1)
    row = await selfchecks.upload_file(
        session,
        platform,
        principal,
        kind=kind,
        filename=file.filename or "upload",
        content_type=file.content_type or "application/octet-stream",
        data=data,
    )
    return UploadOut(file_id=row.id, kind=row.kind, scan=row.scan, content_type=row.content_type)


_ = (status, Header, Upload, ensure_subject)
