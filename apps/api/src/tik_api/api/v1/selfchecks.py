"""Checks a person starts for their own wallet, and the lists that help them fill the forms."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from tik_api.deps import PlatformDep, SystemDB
from tik_api.errors import Problem, problem_responses
from tik_api.models.core import Check, Subject, VerificationRequest
from tik_api.ratelimit import check as rate_check
from tik_api.ratelimit import ip_hash
from tik_api.schemas.checks import CheckInputsIn, ConfirmOtpIn, IdentityInputs, InputsOut, SelfCheckIn
from tik_api.security import Principal, current_principal, require_person
from tik_api.services import checks as check_service
from tik_api.services import selfchecks
from tik_api.services.common import get_or_404
from tik_api.services.subjects import ensure_subject
from tik_api.settings import get_settings
from tik_common import universities
from tik_common.names import transliterate

router = APIRouter(tags=["self-checks"])
Checks = Annotated[Principal, Depends(require_person("tik.checks:write"))]
SELF = {"checks", "identity"}


class IdentityStart(IdentityInputs):
    lang: str = Field(default="fa", pattern="^(fa|en)$")


class IdentityFallback(BaseModel):
    national_id: str = Field(min_length=8, max_length=16)
    name_en: str | None = Field(default=None, max_length=120)
    card_front_file_id: str = Field(max_length=60)
    card_back_file_id: str | None = Field(default=None, max_length=60)
    accepted_consent: bool = False
    lang: str = Field(default="fa", pattern="^(fa|en)$")


def _status(check: Check, request: VerificationRequest) -> dict[str, Any]:
    return {
        "id": check.id,
        "request_id": request.id,
        "type": check.type,
        "status": check.status,
        "result": check.result,
        "assurance_level": check.assurance_level,
        "method": check.method,
        "source": check.source,
        "environment": check.environment,
        "explanation": check.explanation,
        "reason_code": check.reason_code,
        "completed_at": check.completed_at,
        "fallback_offered": bool(check.params.get("fallback_offered"))
        or (check.result == "unable_to_verify" and check.reason_code == "mobile_mismatch"),
        "price": {"amount": check.price, "currency": "IRR"},
    }


@router.post(
    "/identity-checks",
    status_code=status.HTTP_201_CREATED,
    summary="Start my own identity check",
    responses=problem_responses(422, 429),
)
async def start_identity(
    body: IdentityStart, principal: Checks, session: SystemDB, platform: PlatformDep, http: Request, response: Response
) -> dict[str, Any]:
    await rate_check(http, response, "identity_ip", ip_hash(http))
    request, check, out = await selfchecks.start_identity(
        session,
        platform,
        get_settings(),
        principal,
        CheckInputsIn(identity=IdentityInputs(**body.model_dump(exclude={"lang"}))),
        body.lang,
    )
    return {**_status(check, request), "next": out.next, "challenge": out.challenge}


async def _own(session: SystemDB, principal: Principal, check_id: str) -> tuple[Check, VerificationRequest]:
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    check = await get_or_404(session, Check, check_id)
    request = await session.get(VerificationRequest, check.request_id)
    if subject is None or request is None or check.subject_id != subject.id:
        raise Problem(404, "not-found", "Not found")
    return check, request


@router.get("/identity-checks/{check_id}", summary="Status and assurance level of an identity check")
async def get_identity(check_id: str, principal: Checks, session: SystemDB) -> dict[str, Any]:
    check, request = await _own(session, principal, check_id)
    return _status(check, request)


@router.post("/identity-checks/{check_id}/otp/confirm", summary="Confirm the code sent to the mobile")
async def confirm_identity(
    check_id: str,
    body: ConfirmOtpIn,
    principal: Checks,
    session: SystemDB,
    platform: PlatformDep,
    http: Request,
    response: Response,
) -> InputsOut:
    await rate_check(http, response, "user_write", principal.sub)
    return await check_service.confirm_identity_otp(
        session, platform, principal, check_id, body.challenge_id, body.code
    )


@router.post(
    "/identity-checks/{check_id}/fallback",
    status_code=201,
    summary="The SIM card is in another name: identity by documents and two people",
    responses=problem_responses(409, 429),
)
async def identity_fallback(
    check_id: str, body: IdentityFallback, principal: Checks, session: SystemDB, platform: PlatformDep
) -> dict[str, Any]:
    previous, _request = await _own(session, principal, check_id)
    if previous.type != "identity" or not (
        (previous.result == "unable_to_verify" and previous.reason_code == "mobile_mismatch")
        or previous.params.get("fallback_offered")
    ):
        raise Problem(
            409, "check-not-ready", "The alternative path is offered after a mobile mismatch or a long provider outage"
        )
    if not body.accepted_consent:
        raise Problem(422, "validation-error", "The consent must be accepted")
    from tik_common.national_id import validated_national_id

    code = validated_national_id(body.national_id)
    if code is None:
        raise Problem(422, "invalid-national-id", "The national code is not valid")
    subject = await ensure_subject(session, principal.sub)
    await check_service.identity_attempts_ok(session, subject.id)
    request, checks = await selfchecks._self_request(session, principal, subject, ["identity"], body.lang)
    await selfchecks._self_consent(session, platform, principal, request, checks, body.lang, step_up_bound=None)
    check = checks[0]
    from tik_api import clock
    from tik_api.domain.statuses import CheckStatus
    from tik_api.services import lifecycle
    from tik_api.services.common import hmac_of

    check.attempted_at, check.method = clock.now(), "manual"
    check.params = {**check.params, "national_id_hmac": hmac_of("national_id", code), "fallback_of": previous.id}
    await check_service.put_claim(
        session, check, "national_id", claimed=code, purge_at=clock.now().replace(microsecond=0)
    )
    if body.name_en:
        await check_service.put_claim(session, check, "name_en", claimed=body.name_en)
    uploads = await check_service.link_uploads(
        session, principal.sub, [f for f in (body.card_front_file_id, body.card_back_file_id) if f], check
    )
    check.params = {**check.params, "card_files": [u.id for u in uploads]}
    lifecycle.set_check_status(check, CheckStatus.QUEUED)
    lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
    session.add(
        check_service.new_ops_task(
            "identity_fallback_review",
            check=check,
            tenant_id=check.tenant_id,
            context={"from": previous.id, "card_files": check.params["card_files"]},
        )
    )
    return {**_status(check, request), "next": "manual_review"}


@router.post(
    "/self-checks",
    status_code=201,
    summary="Start a check of my own (degree, work history, certificate or references) for my wallet",
    responses=problem_responses(401, 422),
)
async def start_self_check(
    body: SelfCheckIn, principal: Checks, session: SystemDB, platform: PlatformDep, http: Request, response: Response
) -> dict[str, Any]:
    await rate_check(http, response, "user_write", principal.sub)
    request, check, out = await selfchecks.start_self_check(session, platform, get_settings(), principal, body)
    return {
        **_status(check, request),
        "next": out.next if out else "referees",
        "challenge": out.challenge if out else None,
    }


@router.get("/self-checks/{check_id}", summary="Status of one of my own checks")
async def get_self_check(check_id: str, principal: Checks, session: SystemDB) -> dict[str, Any]:
    check, request = await _own(session, principal, check_id)
    return _status(check, request)


@router.get("/self-checks", summary="My own checks")
async def list_self_checks(principal: Checks, session: SystemDB) -> dict[str, list[dict[str, Any]]]:
    subject = await session.scalar(select(Subject).where(Subject.user_id == principal.sub))
    if subject is None:
        return {"items": []}
    rows = (
        await session.execute(
            select(Check, VerificationRequest)
            .join(VerificationRequest, VerificationRequest.id == Check.request_id)
            .where(Check.subject_id == subject.id, Check.self_initiated.is_(True))
            .order_by(Check.created_at.desc())
            .limit(50)
        )
    ).all()
    return {"items": [_status(check, request) for check, request in rows]}


@router.get("/universities", summary="Universities with their former names and successors")
async def list_universities(
    q: Annotated[str, Query(max_length=100)] = "", limit: Annotated[int, Query(ge=1, le=50)] = 15
) -> dict[str, list[dict[str, Any]]]:
    return {
        "items": [
            {
                "id": u.id,
                "name_fa": u.name_fa,
                "name_en": u.name_en,
                "aliases": list(u.aliases),
                "closed": u.closed,
                "successor": u.successor,
            }
            for u in universities.search(q, limit)
        ]
    }


@router.get("/transliterations", summary="The valid Latin spellings of a Persian name")
async def transliterations(
    name: Annotated[str, Query(min_length=2, max_length=120)],
    principal: Annotated[Principal, Depends(current_principal)],
) -> dict[str, Any]:
    result = transliterate(name)
    return {
        "name": name,
        "forms": list(result.forms),
        "needs_document_check": result.needs_document_check,
        "source": result.source,
    }
