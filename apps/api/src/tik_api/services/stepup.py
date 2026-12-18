"""Fresh one-time-code proof (step-up) before consent, sharing and export (spec §6).

The code is sent by Core (``POST /platform/v1/otp``) to a destination Tik chooses and is *bound* to
a hash of what it authorises: the consent texts, the share's exact contents, the document. A code
issued for one action cannot confirm another. The result is a short-lived token that goes in the
``X-Step-Up-Token`` header of the action itself.
"""

import json
from typing import Any

from tik_api.domain.tokens import bind_hash
from tik_api.errors import Problem
from tik_api.platform import Platform
from tik_api.platform.models import OtpChallenge
from tik_api.security import Principal
from tik_api.services.common import normalize_contact, unseal

PURPOSES = frozenset(
    {"consent", "consent_revoke", "share", "export", "identity", "degree_authorization", "referee", "hr", "work_email"}
)


def binding(purpose: str, *parts: Any) -> str:
    """The hash an OTP is bound to; parts are made canonical so both sides compute the same."""
    return bind_hash(purpose, *[json.dumps(p, sort_keys=True, ensure_ascii=False, default=str) for p in parts])


async def account_destination(platform: Platform, principal: Principal) -> str:
    """Where a signed-in person receives a code: their verified mobile, else their e-mail."""
    user = await platform.get_user(principal.sub)
    destination = user.phone or user.email
    if not destination:
        raise Problem(422, "invalid-contact", "The account has no verified mobile or e-mail")
    return destination


async def start(
    platform: Platform, *, purpose: str, destination: str, bound_to: str, locale: str = "fa"
) -> OtpChallenge:
    if purpose not in PURPOSES:
        raise Problem(422, "validation-error", "Unknown step-up purpose")
    if normalize_contact(destination) is None and "@" not in destination:
        raise Problem(422, "invalid-contact", "The contact is not valid")
    return await platform.send_otp(destination=destination, purpose=purpose, bind_hash=bound_to, locale=locale)


async def verify(platform: Platform, *, otp_id: str, code: str) -> str:
    token = await platform.verify_otp(otp_id=otp_id, code=code)
    if token is None:
        raise Problem(422, "otp-invalid", "Invalid or expired code")
    return token


async def require(platform: Platform, principal: Principal, *, purpose: str, bound_to: str | None) -> None:
    """The action is allowed only with a fresh proof of exactly this action (401 otherwise)."""
    token = principal.step_up
    if not token or not await platform.check_step_up(token, purpose=purpose, bind_hash=bound_to):
        raise Problem(401, "step-up-required", "A fresh one-time code is required", purpose=purpose)


async def require_token(platform: Platform, token: str | None, *, purpose: str, bound_to: str | None) -> None:
    """Same check for people without an account (referees, HR), whose proof comes in the body."""
    if not token or not await platform.check_step_up(token, purpose=purpose, bind_hash=bound_to):
        raise Problem(401, "step-up-required", "A fresh one-time code is required", purpose=purpose)


def invite_destination(tenant_id: str, contact_enc: str) -> str:
    return unseal(tenant_id, contact_enc)
