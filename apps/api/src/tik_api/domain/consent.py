"""Versioned consent texts (spec §3 "consent for each check", §10) and what a consent binds.

Each text says, in plain words: what is checked, from which source, who sees the result, how long it
is kept, and the rights to revoke and to dispute. The candidate's OTP is bound to the hash of the
exact text, so the stored snapshot proves what was agreed to.
"""

import hashlib
from dataclasses import dataclass

LANGS = ("fa", "en")

_REVOKE_FA = (
    "می‌توانید هر زمان رضایت را پس بگیرید: کارهای در جریان متوقف می‌شوند، اشتراک‌ها باطل می‌شوند و "
    "دسترسی کارفرما به گزارش قطع می‌شود. آنچه کارفرما پیش‌تر دیده، قابل «پس گرفتن» نیست."
)
_REVOKE_EN = (
    "You can withdraw consent at any time: work in progress stops, shares are revoked and the "
    "employer loses access to the report. What the employer has already seen cannot be taken back."
)
_DISPUTE_FA = "اگر نتیجه را نادرست می‌دانید، می‌توانید اعتراض کنید؛ بررسی انسانی حداکثر ظرف ۵ روز کاری انجام می‌شود."
_DISPUTE_EN = "If you think a result is wrong you can dispute it; a person reviews it within 5 business days."

TEXTS: dict[str, dict[str, str]] = {
    "identity": {
        "fa": (
            "بررسی هویت: کد ملی و شماره‌ی موبایل شما با یک ارائه‌دهنده‌ی دارای مجوز تطبیق داده می‌شود و عکس کارت ملی "
            "(در صورت ارسال) برای مقایسه‌ی نام خوانده می‌شود. کد ملی فقط تا پایان بررسی (حداکثر ۷۲ ساعت) و عکس کارت "
            "حداکثر ۲۴ ساعت پس از پایان بررسی نگه داشته می‌شود؛ تاریخ تولد هرگز ذخیره نمی‌شود. سازمان درخواست‌دهنده "
            "فقط نتیجه، منبع و سطح اطمینان را می‌بیند، نه کد ملی و نه عکس را. " + _REVOKE_FA + " " + _DISPUTE_FA
        ),
        "en": (
            "Identity check: your national code and mobile number are matched by a licensed provider and the photo "
            "of your national card (if sent) is read to compare your name. The code is kept only until the check "
            "ends (at most 72 hours) and the card photo for at most 24 hours after it ends; your date of birth is "
            "never stored. The requesting organisation sees only the result, its source and its assurance level, "
            "never the code or the photo. " + _REVOKE_EN + " " + _DISPUTE_EN
        ),
    },
    "degree": {
        "fa": (
            "بررسی مدرک تحصیلی: مشخصات و تصویر مدرک شما بررسی می‌شود و در صورت وجود مسیر رسمی، از دانشگاه یا مرجع "
            "صادرکننده استعلام می‌شود (با رضایت‌نامه‌ی شما). تصویر مدرک ۳۰ روز پس از تحویل گزارش حذف می‌شود. "
            "سازمان درخواست‌دهنده نتیجه، منبع و سطح اطمینان را می‌بیند. تیک درباره‌ی رتبه‌ی دانشگاه یا معادل بودن "
            "مدرک نظر نمی‌دهد. " + _REVOKE_FA + " " + _DISPUTE_FA
        ),
        "en": (
            "Degree check: the details and image of your degree are reviewed and, where an official route exists, "
            "the issuing university is asked (with your signed authorisation). The image is deleted 30 days after "
            "the report is delivered. The requesting organisation sees the result, its source and assurance level. "
            "Tik does not judge a university's ranking or a degree's equivalence. " + _REVOKE_EN + " " + _DISPUTE_EN
        ),
    },
    "employment": {
        "fa": (
            "بررسی سابقه‌ی کار: عنوان و بازه‌ی اشتغال شما از کارفرمای قبلی (با فرم تأیید منابع انسانی که مستقل از ادعای "
            "شما پیدا می‌شود) یا با ایمیل سازمانی فعلی یا با سند بیمه‌ی خودتان بررسی می‌شود. هیچ پرسشی درباره‌ی "
            "عملکرد، حقوق یا دلیل خروج پرسیده نمی‌شود. سند ۳۰ روز پس از تحویل گزارش حذف می‌شود. "
            + _REVOKE_FA
            + " "
            + _DISPUTE_FA
        ),
        "en": (
            "Employment check: your title and period of employment are checked with the previous employer (an HR "
            "confirmation form sent to a contact found independently of your claim), with your current work e-mail, "
            "or with an insurance record you provide. Nothing about performance, pay or reason for leaving is "
            "asked. The document is deleted 30 days after the report is delivered. " + _REVOKE_EN + " " + _DISPUTE_EN
        ),
    },
    "certificate": {
        "fa": (
            "بررسی گواهی: شناسه یا لینک تأیید عمومی که صادرکننده‌ی گواهی ارائه می‌دهد بررسی می‌شود؛ در غیر این صورت "
            "سند شما بررسی می‌شود. سند ۳۰ روز پس از تحویل گزارش حذف می‌شود. " + _REVOKE_FA + " " + _DISPUTE_FA
        ),
        "en": (
            "Certificate check: the public verification id or link that the issuer provides is checked; otherwise "
            "your document is reviewed. The document is deleted 30 days after the report is delivered. "
            + _REVOKE_EN
            + " "
            + _DISPUTE_EN
        ),
    },
    "reference": {
        "fa": (
            "استعلام از معرف‌ها: ۲ تا ۵ معرف که خودتان معرفی می‌کنید یک پرسش‌نامه‌ی کوتاه پر می‌کنند. پاسخ‌ها فقط برای "
            "سازمان درخواست‌دهنده نمایش داده می‌شود، نه برای شما؛ شما فقط وضعیت تکمیل را می‌بینید. اشاره‌های حساس "
            "(سلامت، مذهب، قومیت، تأهل، سن و …) پیش از نمایش حذف می‌شود. اطلاعات تماس معرف ۳۰ روز پس از تکمیل و "
            "پاسخ‌ها حداکثر ۱۲ ماه نگه داشته می‌شود. " + _REVOKE_FA + " " + _DISPUTE_FA
        ),
        "en": (
            "Reference check: 2 to 5 referees you name fill in a short questionnaire. The answers are shown only to "
            "the requesting organisation, not to you; you see only the completion status. Sensitive mentions "
            "(health, religion, ethnicity, marital status, age…) are removed before display. A referee's contact is "
            "kept 30 days after completion and answers at most 12 months. " + _REVOKE_EN + " " + _DISPUTE_EN
        ),
    },
    "referee": {
        "fa": (
            "پاسخ شما فقط برای سازمان درخواست‌دهنده نمایش داده می‌شود و خود کاندید آن را نمی‌بیند. اشاره‌های حساس حذف "
            "می‌شود. اطلاعات تماس شما ۳۰ روز پس از تکمیل حذف می‌شود. هر زمان می‌توانید از پاسخ دادن انصراف دهید؛ این "
            "انصراف پیامدی برای کاندید ندارد."
        ),
        "en": (
            "Your answers are shown only to the requesting organisation, never to the candidate. Sensitive mentions "
            "are removed. Your contact details are deleted 30 days after you finish. You may decline at any time; "
            "declining has no consequence for the candidate."
        ),
    },
    "hr": {
        "fa": (
            "فقط عنوان، بازه‌ی اشتغال و نوع همکاری تأیید یا اصلاح می‌شود. پرسشی درباره‌ی عملکرد، حقوق، دلیل خروج یا "
            "استخدام دوباره نیست. پاسخ شما برای بررسی سابقه‌ی همین فرد نگه داشته می‌شود و تماس شما ۳۰ روز بعد حذف می‌شود."
        ),
        "en": (
            "Only the title, period of employment and kind of engagement are confirmed or corrected. Nothing about "
            "performance, pay, reason for leaving or rehire is asked. Your answer is kept to verify this person's "
            "record and your contact is deleted 30 days later."
        ),
    },
}


@dataclass(frozen=True, slots=True)
class ConsentText:
    check_type: str
    lang: str
    version: int
    body: str

    @property
    def body_hash(self) -> str:
        return text_hash(self.body)


def text_hash(body: str) -> str:
    return hashlib.sha256(body.encode()).hexdigest()


def default_texts() -> list[ConsentText]:
    return [ConsentText(kind, lang, 1, body) for kind, by_lang in TEXTS.items() for lang, body in by_lang.items()]
