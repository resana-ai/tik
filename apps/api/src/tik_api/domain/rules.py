"""Pure rules of the checks: independent HR contacts, expiry of credentials, explanations of a
result in neutral words, and the sandbox's inputs. No I/O."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

PUBLIC_MAIL_DOMAINS = frozenset(
    {
        "gmail.com", "googlemail.com", "yahoo.com", "ymail.com", "outlook.com", "hotmail.com", "live.com",
        "msn.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "mail.com", "gmx.com",
        "yandex.com", "yandex.ru", "mail.ru", "zoho.com", "tutanota.com", "chmail.ir", "post.com",
    }
)  # fmt: skip

CONTACT_SOURCES = ("verified_domain", "core_company", "ops_found")


def email_domain(address: str) -> str:
    return address.rsplit("@", 1)[-1].casefold().strip()


def is_public_mail_domain(domain: str) -> bool:
    return domain.casefold() in PUBLIC_MAIL_DOMAINS


def independent_contact_source(
    *,
    contact_domain: str | None,
    verified_domains: set[str],
    core_company_contact: bool = False,
    ops_found: bool = False,
) -> str | None:
    """The independent-source rule (spec §4): an HR contact is used only when it sits on a domain
    that is verified for the claimed company, comes from Core's company record, or was found by
    Tik staff independently of the candidate's claim. A contact only the candidate supplied is not
    independent: the answer is ``None`` and the check goes to an ``OpsTask``."""
    if ops_found:
        return "ops_found"
    if core_company_contact:
        return "core_company"
    if contact_domain and not is_public_mail_domain(contact_domain) and contact_domain.casefold() in verified_domains:
        return "verified_domain"
    return None


def credential_expiry(
    credential_type: str,
    *,
    issued_at: datetime,
    current_employment: bool = False,
    certificate_expires: datetime | None = None,
) -> datetime | None:
    """Validity of a credential (spec §3 "wallet"): identity 24 months, current employment 12 months,
    past employment and degree none, a certificate until it expires itself."""
    if credential_type == "identity":
        return issued_at + timedelta(days=730)
    if credential_type == "employment":
        return issued_at + timedelta(days=365) if current_employment else None
    if credential_type == "certificate":
        return certificate_expires
    return None


def check_expiry(check_type: str, completed_at: datetime) -> datetime | None:
    """How long a *result* can be reused in place of a new check."""
    return {"identity": completed_at + timedelta(days=730), "employment": completed_at + timedelta(days=365)}.get(
        check_type
    )


REASONS_FA = {
    "company_closed": "شرکت تعطیل یا منحل شده و پاسخ‌دهنده‌ای ندارد؛ این نتیجه منفی نیست.",
    "no_response": "پاسخی از منبع دریافت نشد؛ این نتیجه منفی نیست.",
    "university_no_reply": "دانشگاه ظرف مهلت پاسخ نداد؛ این نتیجه منفی نیست.",
    "university_closed": "دانشگاه تعطیل یا ادغام شده و مرجع پاسخ‌گو روشن نیست؛ این نتیجه منفی نیست.",
    "no_official_route": "مسیر رسمی برای تأیید این مورد وجود ندارد؛ فقط سند بررسی شد.",
    "document_unreadable": "سند قابل خواندن نبود.",
    "provider_unavailable": "سرویس استعلام در دسترس نبود.",
    "declined_by_source": "منبع از پاسخ دادن انصراف داد؛ این نتیجه منفی نیست.",
    "no_responses": "هیچ‌یک از معرف‌ها پاسخ ندادند؛ این نتیجه منفی نیست.",
    "mobile_mismatch": "شماره‌ی موبایل با کد ملی تطبیق نداشت.",
    "name_mismatch": "نام روی سند با نام استعلام‌شده یکی نیست.",
    "not_found": "منبع سابقه‌ای با این مشخصات پیدا نکرد.",
    "sandbox": "نتیجه‌ی محیط آزمایشی است و از منبع واقعی نیامده است.",
}
REASONS_EN = {
    "company_closed": "The company has closed and nobody can answer; this is not a negative result.",
    "no_response": "The source did not answer; this is not a negative result.",
    "university_no_reply": "The university did not answer in time; this is not a negative result.",
    "university_closed": "The university has closed or merged and no one is clearly responsible; this is not a negative result.",
    "no_official_route": "There is no official route to verify this; only the document was reviewed.",
    "document_unreadable": "The document could not be read.",
    "provider_unavailable": "The verification service was unavailable.",
    "declined_by_source": "The source declined to answer; this is not a negative result.",
    "no_responses": "None of the referees answered; this is not a negative result.",
    "mobile_mismatch": "The mobile number did not match the national code.",
    "name_mismatch": "The name on the document is not the name that was looked up.",
    "not_found": "The source found no record with these details.",
    "sandbox": "A sandbox result: it did not come from a real source.",
}


def explain_discrepancy(
    claimed: dict[str, str], verified: dict[str, str], labels_fa: dict[str, str], labels_en: dict[str, str]
) -> dict[str, str]:
    """The fixed template of ``prompts/tik/explain-discrepancy`` for when no model answers: the
    claim and the verified value side by side, no judgement (spec §7)."""
    fields = [f for f in claimed if f in verified and claimed[f] != verified[f]]
    same = [f for f in claimed if f in verified and claimed[f] == verified[f]]
    fa_parts = [f"{labels_fa.get(f, f)}: ادعا: {claimed[f]}؛ تأییدشده: {verified[f]}" for f in fields]
    en_parts = [f"{labels_en.get(f, f)}: claimed: {claimed[f]}; verified: {verified[f]}" for f in fields]
    fa = "؛ ".join(fa_parts) + ("." if fa_parts else "")
    en = "; ".join(en_parts) + ("." if en_parts else "")
    if same:
        fa += " " + "، ".join(labels_fa.get(f, f) for f in same) + " یکسان است."
        en += " " + ", ".join(labels_en.get(f, f) for f in same) + " match."
    return {"fa": fa.strip(), "en": en.strip()}


def neutral_reason(code: str | None) -> dict[str, str] | None:
    if code is None:
        return None
    return {
        "fa": REASONS_FA.get(code, REASONS_FA["no_response"]),
        "en": REASONS_EN.get(code, REASONS_EN["no_response"]),
    }


@dataclass(frozen=True, slots=True)
class Outcome:
    """What a worker decided about a check, before it is stored."""

    status: str  # completed | awaiting_provider | manual_review
    result: str | None = None
    method: str | None = None
    assurance_level: str | None = None
    source: str | None = None
    environment: str = "production"
    reason_code: str | None = None
    verified: dict[str, Any] | None = None
    matches: dict[str, str] | None = None


def assurance_for(method: str | None, *, has_source: bool) -> str:
    """The honest label of a result: a registry or the source's own answer is ``source_verified``,
    a reviewed document ``document_reviewed``, anything else ``self_declared``."""
    if method in {"provider_match", "official_registry", "employer_confirmation", "work_email"} and has_source:
        return "source_verified"
    if method in {"document_review", "manual"}:
        return "document_reviewed"
    return "self_declared"
