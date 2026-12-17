"""The kinds of check, their prices, fit to a role and what each one produces (spec §3, §12)."""

from dataclasses import dataclass
from typing import Literal, cast

type CheckType = Literal["identity", "degree", "employment", "certificate", "reference"]
CHECK_TYPES: tuple[CheckType, ...] = ("identity", "degree", "employment", "certificate", "reference")
METHODS = (
    "provider_match",
    "document_review",
    "work_email",
    "employer_confirmation",
    "official_registry",
    "manual",
)
PURPOSES = ("pre_employment", "contractor_engagement", "onboarding")


@dataclass(frozen=True, slots=True)
class CheckSpec:
    type: CheckType
    credential_type: str | None  # the wallet credential a verified result can become
    price_irr: int  # an employer pays this when the check starts (spec §12, toman × 10)
    self_price_irr: int  # a person pays this for the wallet (provider cost recovery)
    needs_input: bool  # the candidate must enter details or documents before it can run
    sla_days: int


SPECS: dict[CheckType, CheckSpec] = {
    "identity": CheckSpec("identity", "identity", 900_000, 490_000, True, 1),
    "degree": CheckSpec("degree", "degree", 3_900_000, 1_490_000, True, 20),
    "employment": CheckSpec("employment", "employment", 3_500_000, 1_490_000, True, 7),
    "certificate": CheckSpec("certificate", "certificate", 1_500_000, 1_490_000, True, 2),
    "reference": CheckSpec("reference", "reference_summary", 4_500_000, 2_900_000, True, 7),
}

# a package of identity + 2 employment + references costs 990,000 toman, below the sum of its parts
STANDARD_PACKAGE_PRICE = 9_900_000

# roles for which a check is usually unrelated: the buyer gets a fit warning, not a refusal
ROLE_FAMILIES = {
    "frontline": ("کارگر", "فروشنده", "راننده", "پیک", "انباردار", "کارمند فروشگاه", "driver", "courier", "cashier"),
    "office": (),
}


def spec_of(check_type: str) -> CheckSpec:
    """The spec of a check type named by a string from a request, a row or an event."""
    return SPECS[cast(CheckType, check_type)]


def unit_price(check_type: str) -> int:
    return spec_of(check_type).price_irr


def fit_warnings(purpose: str, role_title: str | None, check_types: list[str]) -> list[dict[str, str]]:
    """A degree check for a role that does not ask for a degree is flagged, never blocked."""
    warnings: list[dict[str, str]] = []
    title = (role_title or "").casefold()
    frontline = any(word.casefold() in title for word in ROLE_FAMILIES["frontline"])
    if "degree" in check_types and frontline:
        warnings.append({"check": "degree", "code": "degree_unrelated_to_role"})
    if "reference" in check_types and purpose == "contractor_engagement" and "employment" in check_types:
        warnings.append({"check": "employment", "code": "employment_unrelated_to_contract"})
    return warnings
