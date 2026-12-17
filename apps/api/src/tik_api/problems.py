"""Tik's RFC 9457 problem types (spec §6 "error codes") with fa/en titles.

``type`` is ``https://tik.resana.ai/problems/<slug>``; ``code`` is the slug with underscores. Titles
are short and plain for a person on a phone; ``detail`` carries the specific reason.
"""

from typing import Any

from tik_api.errors import Problem
from tik_api.i18n import register_titles

TITLES: dict[str, dict[str, str]] = {
    "request-view-name-taken": {
        "fa": "این نام قبلاً استفاده شده است. نام دیگری بنویسید.",
        "en": "A pinned view already has that name. Choose another name.",
    },
    "request-view-limit": {
        "fa": "برای ذخیرهٔ نمای تازه، یکی از ۲۰ نمای سنجاق‌شده را بردارید.",
        "en": "Unpin one of your 20 views before saving another.",
    },
    "consent-required": {"fa": "برای این بررسی هنوز اجازه نداده‌اند", "en": "No active consent for this check"},
    "consent-revoked": {"fa": "رضایت این مورد پس گرفته شده است", "en": "Consent for this was revoked"},
    "step-up-required": {"fa": "برای این کار یک کد جدید لازم است", "en": "A fresh one-time code is required"},
    "invalid-national-id": {"fa": "کد ملی معتبر نیست", "en": "The national code is not valid"},
    "identity-attempts-exceeded": {
        "fa": "تعداد تلاش‌ها زیاد شد؛ بعداً دوباره امتحان کنید",
        "en": "Too many identity attempts",
    },
    "provider-unavailable": {
        "fa": "منبع بررسی فعلاً جواب نمی‌دهد؛ کمی بعد دوباره امتحان کنید",
        "en": "The verification provider is unavailable",
    },
    "token-invalid": {"fa": "این لینک دیگر کار نمی‌کند", "en": "Invalid or expired link"},
    "referee-is-candidate": {
        "fa": "برای معرف، شماره یا ایمیل خودتان را ننویسید",
        "en": "A referee cannot be the candidate",
    },
    "reference-limit": {"fa": "تعداد معرف‌ها باید بین ۲ تا ۵ باشد", "en": "Between 2 and 5 referees are required"},
    "field-not-disclosable": {
        "fa": "این مورد را نمی‌توان نشان داد",
        "en": "This item cannot be shown",
    },
    "share-unavailable": {"fa": "این اشتراک تمام یا قطع شده است", "en": "This share is expired or revoked"},
    "purpose-required": {"fa": "بنویسید این بررسی را برای چه می‌خواهید", "en": "A purpose is required"},
    "insufficient-credit": {
        "fa": "اعتبار سازمان برای این درخواست کافی نیست",
        "en": "Not enough credit for this request",
    },
    "report-not-ready": {"fa": "گزارش نهایی هنوز آماده نیست", "en": "The final report is not ready yet"},
    "dispute-window-closed": {"fa": "مهلت اعتراض گذشته است", "en": "The dispute window has closed"},
    "invalid-transition": {"fa": "الان نمی‌شود این کار را انجام داد", "en": "Not allowed in the current status"},
    "otp-invalid": {"fa": "کد تأیید درست نیست یا منقضی شده", "en": "Invalid or expired code"},
    "otp-rate-limited": {"fa": "زیاد کد خواسته‌اید؛ کمی بعد دوباره امتحان کنید", "en": "Too many code requests"},
    "reminder-too-soon": {
        "fa": "هر ۲۴ ساعت فقط یک یادآوری می‌توانید بفرستید",
        "en": "A manual reminder is allowed once per 24 hours",
    },
    "notice-period-too-short": {
        "fa": "متقاضی باید حداقل ۵ روز کاری فرصت توضیح داشته باشد",
        "en": "The candidate needs at least 5 business days to respond",
    },
    "human-action-required": {
        "fa": "این کار را باید خودتان انجام دهید، نه دستیار هوشمند",
        "en": "A person must do this",
    },
    "two-person-rule": {"fa": "نفر دوم هم باید این تصمیم را تأیید کند", "en": "A second person must approve"},
    "file-rejected": {"fa": "این فایل قبول نشد؛ یک عکس یا PDF دیگر بفرستید", "en": "The file was not accepted"},
    "file-infected": {"fa": "این فایل امن نیست؛ فایل دیگری بفرستید", "en": "The file did not pass the safety scan"},
    "work-email-domain": {
        "fa": "نتوانستیم تأیید کنیم این ایمیل مال یک شرکت است",
        "en": "This e-mail domain cannot be tied to a company",
    },
    "test-data-not-allowed": {
        "fa": "داده‌ی آزمایشی وارد کیف واقعی نمی‌شود",
        "en": "Test data never enters a real wallet",
    },
    "check-not-ready": {"fa": "این بررسی هنوز به این مرحله نرسیده است", "en": "The check is not ready for this"},
    "no-matching-credential": {
        "fa": "مدرک معتبری از این نوع در کیفتان ندارید",
        "en": "No valid credential of this kind in your wallet",
    },
    "share-limit": {
        "fa": "تعداد اشتراک‌های فعالتان پر شده است؛ اول یکی را قطع کنید",
        "en": "Concurrent share limit reached",
    },
    "expiry-too-long": {
        "fa": "پلن شما اجازه‌ی این تاریخ را نمی‌دهد؛ تاریخ نزدیک‌تری انتخاب کنید",
        "en": "The expiry exceeds your plan's limit",
    },
    "package-in-use": {"fa": "این بسته در چند درخواست استفاده شده است", "en": "The package is in use"},
    "unknown-package": {"fa": "بسته پیدا نشد", "en": "Unknown package"},
    "invalid-contact": {"fa": "راه تماس معتبر نیست", "en": "The contact is not valid"},
    "duplicate-external-ref": {"fa": "این شماره‌ی پیگیری قبلاً استفاده شده است", "en": "This reference is already used"},
    "manager-required": {
        "fa": "حداقل یکی از معرف‌ها باید مدیر باشد",
        "en": "At least one manager referee is required",
    },
    "replacement-limit": {"fa": "حداکثر ۲ معرف جایگزین مجاز است", "en": "At most 2 replacement referees are allowed"},
    "consent-text-missing": {"fa": "متن رضایت پیدا نشد", "en": "Consent text missing"},
    "sandbox-only": {"fa": "این نتیجه از محیط آزمایشی است", "en": "This is a sandbox result"},
}
register_titles(TITLES)


def not_found(what: str = "Not found") -> Problem:
    return Problem(404, "not-found", what)


def invalid_transition(current: str, target: str, **extra: Any) -> Problem:
    return Problem(
        409,
        "invalid-transition",
        "Not allowed in the current status",
        f"{current} → {target}",
        current=current,
        target=target,
        **extra,
    )


def human_required() -> Problem:
    return Problem(403, "human-action-required", "A person must do this", requires_human=True)
