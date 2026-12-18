"""A person's own checks for the wallet, uploads, and sharing a credential in place of a check
(spec §3 "self-initiated", "use of the wallet")."""

import hashlib
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import checktypes, disclosure
from tik_api.domain.statuses import CheckStatus, RequestStatus
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import PERSONAL, Check, CheckConsent, Subject, Upload, VerificationRequest
from tik_api.models.wallet import Credential, Share
from tik_api.platform import Platform
from tik_api.platform.models import StoredFile
from tik_api.schemas.checks import CheckInputsIn, InputsOut, RefereeIn, SelfCheckIn
from tik_api.schemas.wallet import AudienceIn, ShareCreate
from tik_api.security import Principal
from tik_api.services import checks as check_service
from tik_api.services import consents, lifecycle, providers, references, shares, stepup, wallet
from tik_api.services.common import audit, consent_retention, seal
from tik_api.services.subjects import ensure_subject
from tik_api.settings import Settings, get_settings

log = structlog.get_logger()
UPLOAD_KINDS = ("id_card_front", "id_card_back", "document", "evidence")
MAX_UPLOAD = 8 * 1024 * 1024


async def upload_file(
    session: AsyncSession,
    platform: Platform,
    principal: Principal,
    *,
    kind: str,
    filename: str,
    content_type: str,
    data: bytes,
) -> Upload:
    """A document or card photo goes to Core ``files`` (scanned, encrypted, deleted on a timer); Tik
    keeps only its id and who it belongs to."""
    if kind != "evidence":
        await providers.require_checks(session, get_settings(), ["identity"] if kind.startswith("id_card") else [])
    if kind not in UPLOAD_KINDS:
        raise Problem(422, "validation-error", "Unknown upload kind")
    if not data or len(data) > MAX_UPLOAD:
        raise Problem(413 if data else 422, "file-rejected", "The file was not accepted")
    stored: StoredFile = await platform.store_file(
        filename=filename[:120] or "upload", content_type=content_type, data=data, purpose=f"tik.{kind}", org_id=None
    )
    if stored.scan == "infected":
        await platform.delete_file(stored.file_id)
        raise Problem(422, "file-infected", "The file did not pass the safety scan")
    upload = Upload(
        id=stored.file_id,
        tenant_id=PERSONAL,
        user_id=principal.sub,
        kind=kind,
        scan=stored.scan,
        content_type=stored.content_type,
        delete_at=clock.now() + timedelta(days=30 if kind != "id_card_front" and kind != "id_card_back" else 3),
    )
    session.add(upload)
    await session.flush()
    return upload


async def _self_request(
    session: AsyncSession, principal: Principal, subject: Subject, kinds: list[str], lang: str
) -> tuple[VerificationRequest, list[Check]]:
    now = clock.now()
    request = VerificationRequest(
        id=new_id("vrq"),
        tenant_id=PERSONAL,
        subject_id=subject.id,
        requested_by=principal.sub,
        purpose="self",
        status=RequestStatus.AWAITING_CONSENT.value,
        source="self",
        locale=lang,
        price_estimate=sum(checktypes.spec_of(k).self_price_irr for k in kinds),
        test_mode=False,
        retention_until=now + timedelta(days=365),
    )
    session.add(request)
    await session.flush()
    rows = [
        Check(
            id=new_id("chk"),
            tenant_id=PERSONAL,
            request_id=request.id,
            subject_id=subject.id,
            type=kind,
            status="pending_consent",
            self_initiated=True,
            price=checktypes.spec_of(kind).self_price_irr,
            params={"slot": 1},
        )
        for kind in kinds
    ]
    session.add_all(rows)
    await session.flush()
    return request, rows


async def _self_consent(
    session: AsyncSession,
    platform: Platform,
    principal: Principal,
    request: VerificationRequest,
    checks: list[Check],
    lang: str,
    *,
    step_up_bound: str | None,
) -> CheckConsent:
    texts = await consents.current_texts(session, [c.type for c in checks], lang)
    if step_up_bound is not None:
        await stepup.require(platform, principal, purpose="consent", bound_to=step_up_bound)
    snapshot: dict[str, Any] = {
        "request_id": request.id,
        "organization": None,
        "subject_id": request.subject_id,
        "self_initiated": True,
        "checks": [{"id": c.id, "type": c.type} for c in checks],
        "texts": {k: {"version": v.version, "lang": v.lang, "hash": v.body_hash} for k, v in texts.items()},
        "granted_at": clock.now().isoformat(),
        "otp_proof": hashlib.sha256((principal.step_up or "").encode()).hexdigest()[:24],
    }
    consent = CheckConsent(
        id=new_id("cns"),
        tenant_id=PERSONAL,
        request_id=request.id,
        subject_id=request.subject_id or "",
        check_ids=[c.id for c in checks],
        consent_text_versions=snapshot["texts"],
        snapshot=snapshot,
        snapshot_sig=consents.sign_snapshot(snapshot),
        granted_at=clock.now(),
        retention_until=consent_retention(clock.now()),
    )
    try:
        consent.core_grant_id = await platform.create_grant(
            idempotency_key=f"tik-consent:{consent.id}",
            user_id=principal.sub,
            org_id=None,
            purpose=consents.GRANT_PURPOSE,
            resource=f"user:{principal.sub}",
            scope=sorted({c.type for c in checks}),
        )
    except Problem:
        log.warning("grant_deferred", request_id=request.id)
    session.add(consent)
    await session.flush()
    for check in checks:
        lifecycle.set_check_status(check, CheckStatus.CONSENTED, consent_id=consent.id)
        lifecycle.set_check_status(check, CheckStatus.AWAITING_INPUT)
    await lifecycle.recompute_request(session, request)
    return consent


def self_consent_binding(check_type: str, texts_hash: str) -> str:
    return stepup.binding("consent", "self", check_type, texts_hash)


async def start_identity(
    session: AsyncSession, platform: Platform, settings: Settings, principal: Principal, body: CheckInputsIn, lang: str
) -> tuple[VerificationRequest, Check, InputsOut]:
    await providers.require_checks(session, settings, ["identity"])
    data = body.identity
    if data is None or not data.accepted_consent:
        raise Problem(422, "validation-error", "The identity inputs and the consent are required")
    subject = await ensure_subject(session, principal.sub)
    await check_service.identity_attempts_ok(session, subject.id)
    request, checks = await _self_request(session, principal, subject, ["identity"], lang)
    await _self_consent(
        session, platform, principal, request, checks, lang, step_up_bound=None
    )  # the one-time code to the mobile is the proof
    out = await check_service.submit_inputs(session, platform, settings, principal, checks[0].id, body)
    return request, checks[0], out


async def start_self_check(
    session: AsyncSession, platform: Platform, settings: Settings, principal: Principal, body: SelfCheckIn
) -> tuple[VerificationRequest, Check, InputsOut | None]:
    if body.type == "identity":
        request, check, out = await start_identity(session, platform, settings, principal, body.inputs, body.lang)
        return request, check, out
    await providers.require_checks(session, settings, [body.type])
    if not body.accepted_consent:
        raise Problem(422, "validation-error", "The consent must be accepted")
    subject = await ensure_subject(session, principal.sub)
    request, checks = await _self_request(session, principal, subject, [body.type], body.lang)
    texts = await consents.current_texts(session, [body.type], body.lang)
    bound = self_consent_binding(body.type, texts[body.type].body_hash)
    await _self_consent(session, platform, principal, request, checks, body.lang, step_up_bound=bound)
    check = checks[0]
    if body.type == "reference":
        if body.referees:
            await references.add_referees(session, platform, settings, principal, request.id, body.referees)
        return request, check, None
    out = await check_service.submit_inputs(session, platform, settings, principal, check.id, body.inputs)
    return request, check, out


async def _reuse_selection(
    session: AsyncSession,
    principal: Principal,
    check_id: str,
    credential_id: str,
    fields: list[str] | None,
) -> tuple[Subject, VerificationRequest, Check, Credential, CheckConsent | None, ShareCreate]:
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    check = await session.get(Check, check_id, with_for_update=True)
    if check is None or subject is None:
        raise Problem(404, "not-found", "Not found")
    request = await session.get(VerificationRequest, check.request_id)
    if request is None or request.tenant_id == PERSONAL or (request.subject_id and request.subject_id != subject.id):
        raise Problem(404, "not-found", "Not found")
    if (
        CheckStatus(check.status) not in {CheckStatus.PENDING_CONSENT, CheckStatus.AWAITING_INPUT}
        or request.status not in {RequestStatus.AWAITING_CONSENT, RequestStatus.IN_PROGRESS}
        or check.started_at is not None
        or check.billed_at is not None
    ):
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    consent = None
    if check.status == CheckStatus.AWAITING_INPUT:
        if check.subject_id != subject.id or request.subject_id != subject.id:
            raise Problem(404, "not-found", "Not found")
        consent = check_service.require_consent(
            await session.get(CheckConsent, check.consent_id) if check.consent_id else None
        )
        if (
            consent.tenant_id != request.tenant_id
            or check.tenant_id != request.tenant_id
            or consent.request_id != request.id
            or consent.subject_id != subject.id
            or check.id not in consent.check_ids
        ):
            raise Problem(403, "consent-required", "No active consent for this check")
    credential = await session.get(Credential, credential_id)
    if (
        credential is None
        or credential.user_id != principal.sub
        or credential.type != checktypes.spec_of(check.type).credential_type
    ):
        raise Problem(422, "no-matching-credential", "No valid credential of this kind in your wallet")
    if wallet.credential_state(credential) != "active":
        raise Problem(422, "no-matching-credential", "No valid credential of this kind in your wallet")
    if credential.environment == "sandbox" and not request.test_mode:
        raise Problem(422, "test-data-not-allowed", "Test data never enters a real wallet")
    allowed = fields if fields is not None else disclosure.minimal_fields(credential.type)
    body = ShareCreate(
        credential_ids=[credential.id],
        disclosed_fields={credential.id: allowed},
        audience=AudienceIn(type="org", org_id=request.tenant_id),
        expires_in_days=30,
    )
    return subject, request, check, credential, consent, body


async def reuse_binding(
    session: AsyncSession, principal: Principal, *, invite_token: str, check_id: str, credential_id: str
) -> str:
    """Bind the portal's proof to the exact organisation, check, credential and minimal selection."""
    _, invited = await consents.resolve_invite(session, invite_token)
    _, request, check, _, consent, body = await _reuse_selection(session, principal, check_id, credential_id, None)
    if invited.id != request.id or consent is None:
        raise Problem(404, "not-found", "Not found")
    return shares.share_binding(
        body.credential_ids, body.disclosed_fields, body.audience.model_dump(exclude_none=True), 30, for_check=check.id
    )


async def fulfill_with_credential(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    principal: Principal,
    check_id: str,
    credential_id: str,
    fields: list[str] | None,
) -> Check:
    """Reuse an active wallet credential instead of starting a paid check (spec §3)."""
    subject, request, check, credential, consent, body = await _reuse_selection(
        session, principal, check_id, credential_id, fields
    )
    # Existing pending-consent API calls use their original share proof. In
    # the portal the person already consented to this check before choosing
    # a credential. Require a check-specific proof and keep that same grant.
    share = await shares.create_share(
        session, platform, settings, principal, body, for_check=check.id if consent else None
    )
    allowed = share.disclosed_fields[credential.id]
    request.subject_id = subject.id
    claims = wallet.claims_of(credential)
    if consent is None:
        consent = await consents_for_fulfilment(session, platform, request, check, subject, credential)
    check.consent_id, check.subject_id = consent.id, subject.id
    check.result, check.assurance_level, check.source = (
        "verified",
        credential.assurance_level,
        f"credential:{credential.id}",
    )
    check.method, check.environment, check.completed_at = (
        "official_registry" if credential.assurance_level == "source_verified" else "document_review",
        credential.environment,
        clock.now(),
    )
    check.evidence_refs, check.fulfilled_by_credential_id = [share.id, credential.id], credential.id
    mapping = {
        "employer": "employer",
        "title": "title",
        "institution": "institution",
        "degree": "degree",
        "field": "field",
        "graduation_year": "graduation_year",
        "name": "name",
        "issuer": "issuer",
    }
    for field in allowed:
        if field in mapping and field in claims:
            await check_service.put_claim(session, check, mapping[field], verified=str(claims[field]))
    if "period_from" in allowed and claims.get("period_from"):
        period = f"{claims['period_from']}..{claims.get('period_to') or ''}"
        await check_service.put_claim(session, check, "period", verified=period)
    lifecycle.set_check_status(check, CheckStatus.FULFILLED_BY_CREDENTIAL)
    lifecycle.emit_check_completed(session, check, request, clock.now())
    await lifecycle.recompute_request(session, request)
    audit(
        session,
        tenant_id=check.tenant_id,
        actor=principal.sub,
        action="check.fulfill_with_credential",
        target=check.id,
        details={"credential": credential.id},
    )
    return check


async def consents_for_fulfilment(
    session: AsyncSession,
    platform: Platform,
    request: VerificationRequest,
    check: Check,
    subject: Subject,
    credential: Credential,
) -> CheckConsent:
    now = clock.now()
    snapshot = {
        "request_id": request.id,
        "kind": "credential_share",
        "credential_id": credential.id,
        "check": {"id": check.id, "type": check.type},
        "granted_at": now.isoformat(),
    }
    consent = CheckConsent(
        id=new_id("cns"),
        tenant_id=request.tenant_id,
        request_id=request.id,
        subject_id=subject.id,
        check_ids=[check.id],
        consent_text_versions={},
        snapshot=snapshot,
        snapshot_sig=consents.sign_snapshot(snapshot),
        granted_at=now,
        retention_until=consent_retention(now),
    )
    try:
        consent.core_grant_id = await platform.create_grant(
            idempotency_key=f"tik-consent:{consent.id}",
            user_id=subject.user_id,
            org_id=request.tenant_id,
            purpose=consents.GRANT_PURPOSE,
            resource=f"org:{request.tenant_id}",
            scope=[check.type],
        )
    except Problem:
        log.warning("grant_deferred", request_id=request.id)
    session.add(consent)
    await session.flush()
    return consent


async def add_to_wallet(session: AsyncSession, principal: Principal, check_id: str) -> Credential:
    """The candidate chooses to keep a verified result of an employer's check in their own wallet."""
    check, request, consent = await check_service.owned_check(session, principal, check_id)
    check_service.require_consent(consent)
    if request.test_mode or (check.environment == "sandbox" and request.tenant_id != PERSONAL and request.test_mode):
        raise Problem(422, "test-data-not-allowed", "Test data never enters a real wallet")
    if check.result != "verified" or CheckStatus(check.status) is not CheckStatus.COMPLETED:
        raise Problem(409, "check-not-ready", "Only a verified result can be added to the wallet")
    credential = await wallet.issue_from_check(session, check, visibility=False)
    if credential is None:
        raise Problem(409, "check-not-ready", "This result cannot become a credential yet")
    return credential


_ = (RefereeIn, Share, seal)
