"""The HR form of a previous employer: one minute, no account, three questions only (spec §3).

Only the title, the period and the kind of engagement are confirmed or corrected. Nothing about
performance, pay, reason for leaving or rehire is ever asked, and the code below has no field for it.
"""

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain.tokens import hash_token
from tik_api.errors import Problem
from tik_api.models.core import Check, CheckConsent, VerificationRequest
from tik_api.models.people import EmploymentConfirmation
from tik_api.platform import Platform
from tik_api.services import checks as check_service
from tik_api.services import stepup
from tik_api.services.common import audit, seal, unseal
from tik_common.names import match_names

ENGAGEMENT = ("employee", "contractor", "freelance", "intern")


async def resolve(session: AsyncSession, token: str, *, for_update: bool = False) -> EmploymentConfirmation:
    stmt = select(EmploymentConfirmation).where(EmploymentConfirmation.token_hash == hash_token(token))
    row = await session.scalar(stmt.with_for_update() if for_update else stmt)
    if row is None or row.status in {"responded", "expired"} or row.expires_at < clock.now():
        raise Problem(410, "token-invalid", "Invalid or expired link")
    check = await session.get(Check, row.check_id)
    consent = await session.get(CheckConsent, check.consent_id) if check and check.consent_id else None
    if (
        check is None
        or consent is None
        or consent.revoked_at is not None
        or check.status in {"cancelled", "completed", "expired"}
    ):
        raise Problem(410, "token-invalid", "Invalid or expired link")
    return row


def binding(row: EmploymentConfirmation) -> str:
    return stepup.binding("hr", row.token_hash)


async def open_form(session: AsyncSession, token: str, lang: str) -> dict[str, Any]:
    from tik_api.services.consents import current_texts

    row = await resolve(session, token, for_update=True)
    check = await session.get(Check, row.check_id)
    assert check is not None
    request = await session.get(VerificationRequest, check.request_id)
    claims = await check_service.read_claims(session, check)
    texts = await current_texts(session, ["hr"], lang)
    if row.status == "sent":
        row.status = "opened"
    return {
        "candidate_name": request.candidate_name if request else None,
        "employer": claims.get("employer"),
        "claimed": {
            "title": claims.get("title"),
            "period": claims.get("period"),
            "employment_type": claims.get("employment_type"),
        },
        "engagement_options": list(ENGAGEMENT),
        "expires_at": row.expires_at,
        "official_domain": "tik.resana.ai",
        "consent": {"version": texts["hr"].version, "body": texts["hr"].body, "hash": texts["hr"].body_hash},
        "asked": ["title", "period", "employment_type"],
    }


async def start_otp(session: AsyncSession, platform: Platform, token: str, lang: str) -> Any:
    row = await resolve(session, token)
    return await stepup.start(
        platform, purpose="hr", destination=unseal(row.tenant_id, row.contact_enc), bound_to=binding(row), locale=lang
    )


async def respond(
    session: AsyncSession,
    platform: Platform,
    token: str,
    *,
    response: str,
    title: str | None,
    period: str | None,
    engagement: str | None,
    step_up: str | None,
) -> EmploymentConfirmation:
    from tik_api.services.results import complete_check

    row = await resolve(session, token, for_update=True)
    await stepup.require_token(platform, step_up, purpose="hr", bound_to=binding(row))
    check = await session.get(Check, row.check_id, with_for_update=True)
    assert check is not None
    request = await session.get(VerificationRequest, check.request_id)
    assert request is not None
    claims = await check_service.read_claims(session, check)
    if response in {"confirmed", "corrected"} and not (title or response == "confirmed"):
        raise Problem(422, "validation-error", "A corrected title is required")
    now = clock.now()
    row.response, row.status, row.responded_at = response, "responded", now
    row.token_hash = hash_token("spent:" + row.id)  # a link works once
    if title:
        row.confirmed_title_enc = seal(row.tenant_id, title)
    row.confirmed_period, row.confirmed_kind = period, engagement
    claimed_title, claimed_period = claims.get("title", ""), claims.get("period", "")
    if response == "confirmed":
        verified = {"employer": claims.get("employer", ""), "title": claimed_title, "period": claimed_period}
        result = "verified"
    elif response == "corrected":
        verified = {
            "employer": claims.get("employer", ""),
            "title": title or claimed_title,
            "period": period or claimed_period,
        }
        same = match_names(claimed_title, verified["title"]).value == "exact" and verified["period"] == claimed_period
        result = "verified" if same else "discrepancy"
    else:  # the employer has no such record, or denies one
        verified, result = {}, "not_verified"
    check.params = {**check.params, "hr_response": response}
    await complete_check(
        session,
        platform,
        check,
        request,
        result=result,
        method="employer_confirmation",
        assurance="source_verified",
        source=f"hr:{row.contact_source}",
        verified=verified,
        claimed=claims,
        environment="sandbox" if request.test_mode else "production",
    )
    audit(
        session,
        tenant_id=row.tenant_id,
        actor="hr",
        action="employment.respond",
        target=row.id,
        details={"response": response},
    )
    return row


_ = json
