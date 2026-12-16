"""Rule-based removal of sensitive mentions from a referee's free text (spec §3, §7).

This is the deterministic floor: it runs before any model sees a text and is the whole answer when
no model is available. A sentence that mentions pregnancy, health, religion, ethnicity, marital
status or age is replaced by a neutral marker naming only the category; the rest of the text is kept.
A model (``prompts/tik/redact-sensitive``) may *add* spans, never remove a rule's.
"""

import re
from dataclasses import dataclass

from tik_common.persian import normalize_text

CATEGORIES = ("pregnancy", "health", "religion", "ethnicity", "marital_status", "age")

_FA = {
    "pregnancy": r"(?:حامله|بارداری|باردار|زایمان|آبستن|شیردهی|بچه\s*دار\s*شدن|منتظر\s+(?:فرزند|نوزاد)|حاملگی)",
    "health": (
        r"(?:بیمار(?:ی|ستان|ی‌ها)?|سرطان|دیابت|افسردگی|افسرده|اضطراب|معلول(?:یت)?|ناتوانی\s+جسمی|جراحی|بستری|"
        r"صرع|اعتیاد|معتاد|سلامت\s+روان|روانپزشک|روان‌پزشک|روانشناس|درمان\s+(?:پزشکی|دارویی)|مشکل\s+(?:جسمی|روحی|پزشکی)|"
        r"قرص\s+(?:می‌خورد|مصرف)|مرخصی\s+استعلاجی|ام\s*اس\b|اوتیسم|ناباروری)"
    ),
    "religion": (
        r"(?:مذهب(?:ی)?|مسلمان|شیعه|سنی|مسیحی|یهودی|زرتشتی|بهایی|بهائی|کلیسا|کنیسه|آتشکده|نماز|روزه|رمضان|"
        r"حجاب|چادر|محجبه|بی‌دین|ملحد|دیندار|دین‌دار|روحانی|حاج\s*آقا|عقاید\s+مذهبی|ایمان\s+مذهبی)"
    ),
    "ethnicity": (
        r"(?:قومیت|نژاد|تبار|(?:اهل|از|اصالتاً|اصالتا|لهجه(?:‌ی)?|زبان)\s+(?:ترک|کرد|لر|بلوچ|عرب|ترکمن|گیلک|مازنی|ارمنی|آذری)|"
        r"آذری|ارمنی|بلوچ|ترکمن|گیلک|مازنی|کردستانی|خوزستانی\s+بود)"
    ),
    "marital_status": (
        r"(?:متأهل|متاهل|مجرد|ازدواج|همسر(?:ش|ی|م)?|طلاق|مطلقه|نامزد|بچه‌دار|بچه\s*دار|فرزند(?:ان|ش|دار)?|عروسی|"
        r"بیوه|زن\s+و\s+بچه|شوهر)"
    ),
    "age": r"(?:\d+\s*(?:ساله|سالگی)|سن(?:ش|\s+(?:بالا|پایین|کم|زیاد))?\b|جوان\s*بود|مسن|سالمند|پیر(?:\s+(?:بود|شده)|تر)|میانسال|بازنشسته)",
}
_EN = {
    "pregnancy": r"\b(?:pregnan\w*|maternity|expecting\s+a\s+baby|having\s+a\s+baby|due\s+date|breastfeed\w*)\b",
    "health": (
        r"\b(?:ill(?:ness)?|sick(?:ness)?|cancer|diabet\w*|depress\w*|anxiety|disab\w*|surgery|hospital\w*|"
        r"therapy|therapist|medical\s+(?:condition|leave|issue)|mental\s+health|addict\w*|epilep\w*|"
        r"chronic|autis\w*|infertil\w*|medication)\b"
    ),
    "religion": (
        r"\b(?:relig\w*|muslim|shia|sunni|christian|jewish|zoroastrian|bah[a']i|church|mosque|synagogue|"
        r"prayer|pray\w*|hijab|atheist|devout|faith)\b"
    ),
    "ethnicity": r"\b(?:ethnic\w*|race|racial|kurdish|baluch\w*|turkmen|arab\s+descent|azeri|armenian|lori?)\b",
    "marital_status": (
        r"\b(?:married|marriage|single\s+(?:mother|father|parent|man|woman)|unmarried|divorc\w*|wife|husband|"
        r"spouse|fianc\w*|engaged|children|kids|newlywed\w*|widow\w*)\b"
    ),
    "age": r"\b(?:\d+\s*(?:years?\s+old|yo|y/o)|aged?\s+\d+|elderly|too\s+old|too\s+young|middle[- ]aged|retire\w*)\b",
}
_COMPILED = {cat: (re.compile(_FA[cat]), re.compile(_EN[cat], re.IGNORECASE)) for cat in CATEGORIES}
_SENTENCES = re.compile(r"(?<=[.!?؟؛\n])\s+|\n+")
MARKER = {
    "fa": "[بخشی حذف شد: اشاره‌ی حساس]",
    "en": "[removed: sensitive mention]",
}


@dataclass(frozen=True, slots=True)
class Span:
    start: int
    end: int
    category: str


@dataclass(frozen=True, slots=True)
class Redacted:
    text: str
    spans: tuple[Span, ...]
    categories: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return bool(self.spans)


def _categories_of(sentence: str) -> list[str]:
    normalised = normalize_text(sentence)
    return [cat for cat, (fa, en) in _COMPILED.items() if fa.search(normalised) or en.search(normalised)]


def find_sensitive(text: str) -> list[Span]:
    """Sentence-level spans (offsets into ``text``) that mention a sensitive category."""
    spans: list[Span] = []
    cursor = 0
    for piece in _SENTENCES.split(text):
        if not piece:
            continue
        start = text.find(piece, cursor)
        if start < 0:  # pragma: no cover - split pieces always come from text
            continue
        cursor = start + len(piece)
        spans.extend(Span(start, cursor, cat) for cat in _categories_of(piece)[:1])
    return spans


def redact(text: str, *, lang: str = "fa", extra: list[Span] | None = None) -> Redacted:
    """The text with each sensitive sentence replaced by a neutral marker."""
    spans = sorted([*find_sensitive(text), *(extra or [])], key=lambda s: (s.start, s.end))
    merged: list[Span] = []
    for span in spans:
        if merged and span.start <= merged[-1].end:
            last = merged[-1]
            merged[-1] = Span(last.start, max(last.end, span.end), last.category)
        else:
            merged.append(span)
    marker = MARKER.get(lang, MARKER["fa"])
    out, cursor = [], 0
    for span in merged:
        out.append(text[cursor : span.start])
        out.append(marker)
        cursor = span.end
    out.append(text[cursor:])
    return Redacted("".join(out), tuple(merged), tuple(dict.fromkeys(s.category for s in merged)))
