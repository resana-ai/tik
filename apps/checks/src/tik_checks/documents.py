"""Read the fields Tik needs from the text Core ``documents`` extracted from a card or a document.

Deterministic and conservative: a field is returned only when it follows its label, and a low
confidence never becomes a result. It goes to a person (spec §7 "low confidence → human review")."""

import re
from dataclasses import dataclass

from tik_common.national_id import has_valid_check_digit, normalize_national_id
from tik_common.persian import normalize_text, to_latin_digits

_FIRST = re.compile(
    r"(?:^|\n)\s*(?:نام(?!\s*(?:خانوادگی|پدر))|first\s*name|given\s*name)\s*[:：]\s*(.+)", re.IGNORECASE
)
_LAST = re.compile(r"(?:^|\n)\s*(?:نام\s*خانوادگی|last\s*name|surname|family\s*name)\s*[:：]\s*(.+)", re.IGNORECASE)
_FATHER = re.compile(r"(?:^|\n)\s*(?:نام\s*پدر|father'?s?\s*name)\s*[:：]\s*(.+)", re.IGNORECASE)
_NID = re.compile(
    r"(?:کد\s*ملی|شماره\s*ملی|national\s*(?:id|code|number))\s*[:：]?\s*([0-9۰-۹٠-٩\s\-]{8,16})", re.IGNORECASE
)
_NUMBER = re.compile(
    r"(?:شماره\s*(?:مدرک|گواهی|سند)|certificate\s*(?:no|number)|degree\s*(?:no|number))\s*[:：]?\s*([A-Za-z0-9۰-۹\-/]{4,30})",
    re.IGNORECASE,
)
_YEAR = re.compile(
    r"(?:سال\s*(?:فارغ\s*التحصیلی|دریافت)|graduat\w+\s*(?:year|date))\s*[:：]?\s*(1[34]\d\d|20\d\d)", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class CardFields:
    first_name: str | None
    last_name: str | None
    national_id: str | None
    confidence: float

    @property
    def full_name(self) -> str:
        return f"{self.first_name or ''} {self.last_name or ''}".strip()


def _clean(value: str | None) -> str | None:
    if not value:
        return None
    text = normalize_text(value.splitlines()[0]).strip(" :،,.")
    return text or None


def extract_national_card(pages: list[str]) -> CardFields:
    """Name, family name and national code from the two sides of a card; 1.0 only when all three are found."""
    text = "\n".join(pages)
    first = _clean(m.group(1)) if (m := _FIRST.search(text)) else None
    last = _clean(m.group(1)) if (m := _LAST.search(text)) else None
    nid_match = _NID.search(to_latin_digits(text))
    nid = normalize_national_id(nid_match.group(1)) if nid_match else None
    if nid is not None and not has_valid_check_digit(nid):
        nid = None
    found = sum(x is not None for x in (first, last, nid))
    return CardFields(first, last, nid, {0: 0.0, 1: 0.3, 2: 0.6, 3: 1.0}[found])


@dataclass(frozen=True, slots=True)
class DegreeFields:
    number: str | None
    year: str | None
    mentions_university: bool
    confidence: float


def extract_degree(pages: list[str], university_names: list[str]) -> DegreeFields:
    text = to_latin_digits("\n".join(pages))
    number = _NUMBER.search(text)
    year = _YEAR.search(text)
    normalised = normalize_text(text).casefold()
    mentions = any(normalize_text(n).casefold() in normalised for n in university_names if n)
    score = (0.4 if mentions else 0.0) + (0.3 if number else 0.0) + (0.3 if year else 0.0)
    return DegreeFields(number.group(1) if number else None, year.group(1) if year else None, mentions, score)
