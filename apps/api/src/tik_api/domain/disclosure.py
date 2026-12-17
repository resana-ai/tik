"""What a credential holds and what may be disclosed from it (spec §3 "share", §10).

The national code, the date of birth and the photo are not claims of any credential: they cannot
be selected, and the request to disclose them is refused with ``field-not-disclosable``.
"""

from dataclasses import dataclass
from typing import Any

# names a person might ask to disclose; none of them ever exists inside a credential
NEVER_DISCLOSABLE = frozenset(
    {
        "national_id", "national_code", "nid", "birth_date", "date_of_birth", "birthday", "dob",
        "photo", "image", "picture", "selfie", "face", "id_card", "card_image",
    }
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class CredentialSchema:
    type: str
    vct: str
    title_fa: str
    title_en: str
    fields: tuple[str, ...]  # every claim, all selectively disclosable
    default_fields: tuple[str, ...]  # the minimal default of a new share
    validity_months: int | None


SCHEMAS: dict[str, CredentialSchema] = {
    "identity": CredentialSchema(
        "identity", "https://tik.resana.ai/vct/identity", "هویت تأییدشده", "Verified identity",
        ("name_fa", "name_en", "national_id_verified", "nationality"), ("name_fa", "name_en", "national_id_verified"), 24,
    ),
    "degree": CredentialSchema(
        "degree", "https://tik.resana.ai/vct/degree", "مدرک تحصیلی", "Degree",
        ("institution", "degree", "field", "graduation_year", "degree_number"),
        ("institution", "degree", "field", "graduation_year"), None,
    ),
    "employment": CredentialSchema(
        "employment", "https://tik.resana.ai/vct/employment", "سابقه‌ی کار", "Employment",
        ("employer", "title", "period_from", "period_to", "employment_type", "current"),
        ("employer", "title", "period_from", "period_to"), 12,  # 12 months while current, none once ended
    ),
    "certificate": CredentialSchema(
        "certificate", "https://tik.resana.ai/vct/certificate", "گواهی", "Certificate",
        ("name", "issuer", "issued_on", "expires_on"), ("name", "issuer", "issued_on", "expires_on"), None,
    ),
    "reference_summary": CredentialSchema(
        "reference_summary", "https://tik.resana.ai/vct/reference-summary", "خلاصه‌ی معرف‌ها", "Reference summary",
        ("points", "completed_count", "total_count"), ("points", "completed_count", "total_count"), None,
    ),
}  # fmt: skip


def schema_for(credential_type: str) -> CredentialSchema | None:
    return SCHEMAS.get(credential_type)


def is_never_disclosable(field: str) -> bool:
    return field.strip().casefold().replace("-", "_").replace(" ", "_") in NEVER_DISCLOSABLE


def split_fields(credential_type: str, requested: list[str]) -> tuple[list[str], list[str]]:
    """``(allowed, refused)``: a refused field is either never disclosable or not in the schema."""
    schema = SCHEMAS[credential_type]
    allowed = [f for f in requested if f in schema.fields]
    return allowed, [f for f in requested if f not in schema.fields]


def minimal_fields(credential_type: str) -> list[str]:
    return list(SCHEMAS[credential_type].default_fields)


def public_view(claims: dict[str, Any], fields: list[str]) -> dict[str, Any]:
    return {k: v for k, v in claims.items() if k in fields}
