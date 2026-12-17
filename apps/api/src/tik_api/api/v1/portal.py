"""Referees and HR contacts answer without an account: a signed one-time link plus a one-time code."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel, Field

from tik_api.deps import PlatformDep, SystemDB
from tik_api.domain.tokens import hash_token
from tik_api.errors import problem_responses
from tik_api.ratelimit import check as rate_check
from tik_api.schemas.checks import ConfirmOtpIn, OtpChallengeOut, StepUpToken
from tik_api.services import confirmations, references, stepup

router = APIRouter(tags=["portal"])
StepUp = Annotated[str | None, Header(alias="X-Step-Up-Token", description="Proof from the one-time code")]
Lang = Annotated[str, Query(pattern="^(fa|en)$")]


class RefereeResponseIn(BaseModel):
    answers: dict[str, Any] = Field(max_length=40)
    consent: bool
    share_summary_consent: bool = False
    device_id: str | None = Field(default=None, max_length=100)
    lang: Literal["fa", "en"] = "fa"


class DraftIn(BaseModel):
    answers: dict[str, Any] = Field(max_length=40)


class HrResponseIn(BaseModel):
    response: Literal["confirmed", "corrected", "denied", "no_record"]
    title: str | None = Field(default=None, max_length=200)
    period: str | None = Field(default=None, pattern=r"^1[34]\d\d-(0[1-9]|1[0-2])\.\.(1[34]\d\d-(0[1-9]|1[0-2]))?$")
    engagement: Literal["employee", "contractor", "freelance", "intern"] | None = None


async def _limit(http: Request, response: Response, token: str) -> None:
    await rate_check(http, response, "portal_token", hash_token(token)[:24])


def _challenge(c: Any) -> OtpChallengeOut:
    return OtpChallengeOut(challenge_id=c.id, destination_masked=c.destination_masked, expires_at=c.expires_at)


# --- referees ---------------------------------------------------------------------------------------------


@router.get(
    "/reference-invites/{token}",
    summary="The questionnaire, who asks and who will read the answers",
    responses=problem_responses(410),
)
async def get_referee(
    token: str, session: SystemDB, platform: PlatformDep, http: Request, response: Response, lang: Lang = "fa"
) -> dict[str, Any]:
    await _limit(http, response, token)
    return await references.open_referee(session, platform, token, lang)


@router.post(
    "/reference-invites/{token}/otp",
    status_code=201,
    summary="Send a one-time code to the contact the candidate gave",
    responses=problem_responses(410, 429),
)
async def referee_otp(
    token: str, session: SystemDB, platform: PlatformDep, http: Request, response: Response, lang: Lang = "fa"
) -> OtpChallengeOut:
    await _limit(http, response, token)
    await rate_check(http, response, "otp_send", hash_token(token)[:24], slug="otp-rate-limited")
    return _challenge(await references.start_referee_otp(session, platform, token, lang))


@router.post("/reference-invites/{token}/otp/verify", summary="Check the code")
async def referee_otp_verify(
    token: str, body: ConfirmOtpIn, session: SystemDB, platform: PlatformDep, http: Request, response: Response
) -> StepUpToken:
    await _limit(http, response, token)
    await references.resolve_referee(session, token)
    return StepUpToken(step_up_token=await stepup.verify(platform, otp_id=body.challenge_id, code=body.code))


@router.put(
    "/reference-invites/{token}/draft", summary="Save and continue later", responses=problem_responses(401, 410)
)
async def referee_draft(
    token: str,
    body: DraftIn,
    session: SystemDB,
    platform: PlatformDep,
    http: Request,
    response: Response,
    step_up: StepUp = None,
) -> dict[str, str]:
    await _limit(http, response, token)
    await references.save_draft(session, platform, token, body.answers, step_up)
    return {"status": "saved"}


@router.post(
    "/reference-invites/{token}/responses",
    status_code=201,
    summary="Consent and answer",
    responses=problem_responses(401, 410, 422),
)
async def referee_submit(
    token: str,
    body: RefereeResponseIn,
    session: SystemDB,
    platform: PlatformDep,
    http: Request,
    response: Response,
    step_up: StepUp = None,
) -> dict[str, str]:
    await _limit(http, response, token)
    referee = await references.submit_referee(
        session,
        platform,
        token,
        answers=body.answers,
        consent=body.consent,
        share_summary_consent=body.share_summary_consent,
        device_id=body.device_id,
        step_up=step_up,
        lang=body.lang,
    )
    return {"status": "submitted", "reference_id": referee.id}


@router.post(
    "/reference-invites/{token}/decline",
    summary="«I do not want to answer»: no consequence for the candidate",
    responses=problem_responses(410),
)
async def referee_decline(
    token: str, session: SystemDB, platform: PlatformDep, http: Request, response: Response
) -> dict[str, str]:
    await _limit(http, response, token)
    await references.decline_referee(session, platform, token)
    return {"status": "declined"}


# --- HR of a previous employer ------------------------------------------------------------------------------


@router.get(
    "/employment-confirmations/{token}",
    summary="The one-minute form: confirm or correct title and period",
    responses=problem_responses(410),
)
async def get_confirmation(
    token: str, session: SystemDB, http: Request, response: Response, lang: Lang = "fa"
) -> dict[str, Any]:
    await _limit(http, response, token)
    return await confirmations.open_form(session, token, lang)


@router.post(
    "/employment-confirmations/{token}/otp",
    status_code=201,
    summary="Send a one-time code to the HR address",
    responses=problem_responses(410, 429),
)
async def confirmation_otp(
    token: str, session: SystemDB, platform: PlatformDep, http: Request, response: Response, lang: Lang = "fa"
) -> OtpChallengeOut:
    await _limit(http, response, token)
    await rate_check(http, response, "otp_send", hash_token(token)[:24], slug="otp-rate-limited")
    return _challenge(await confirmations.start_otp(session, platform, token, lang))


@router.post("/employment-confirmations/{token}/otp/verify", summary="Check the code")
async def confirmation_otp_verify(
    token: str, body: ConfirmOtpIn, session: SystemDB, platform: PlatformDep, http: Request, response: Response
) -> StepUpToken:
    await _limit(http, response, token)
    await confirmations.resolve(session, token)
    return StepUpToken(step_up_token=await stepup.verify(platform, otp_id=body.challenge_id, code=body.code))


@router.post(
    "/employment-confirmations/{token}",
    status_code=201,
    summary="Confirm, correct, deny or say there is no record",
    responses=problem_responses(401, 410),
)
async def confirmation_respond(
    token: str,
    body: HrResponseIn,
    session: SystemDB,
    platform: PlatformDep,
    http: Request,
    response: Response,
    step_up: StepUp = None,
) -> dict[str, str]:
    await _limit(http, response, token)
    row = await confirmations.respond(
        session,
        platform,
        token,
        response=body.response,
        title=body.title,
        period=body.period,
        engagement=body.engagement,
        step_up=step_up,
    )
    return {"status": "responded", "response": row.response or ""}
