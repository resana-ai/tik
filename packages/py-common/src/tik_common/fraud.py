"""Signals that a reference may not be independent (spec §3 "fraud signals").

Only flags for a person to look at; nothing here rejects a reference by itself.
"""

import re
from collections.abc import Iterable, Sequence

from tik_common.persian import normalize_text

MIN_SECONDS = 60
SIMILARITY_THRESHOLD = 0.6
DISPOSABLE_DOMAINS = frozenset(
    {
        "mailinator.com", "tempmail.com", "temp-mail.org", "10minutemail.com", "guerrillamail.com", "yopmail.com",
        "trashmail.com", "throwawaymail.com", "getnada.com", "maildrop.cc", "sharklasers.com", "dispostable.com",
        "fakeinbox.com", "mohmal.com", "emailondeck.com",
    }
)  # fmt: skip
_WORDS = re.compile(r"[\w‌]+", re.UNICODE)


def _shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = _WORDS.findall(normalize_text(text).casefold())
    if len(words) < n:
        return {tuple(words)} if words else set()
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def similarity(a: str, b: str) -> float:
    """Jaccard similarity of three-word shingles: 1.0 for the same text, 0.0 for nothing shared."""
    sa, sb = _shingles(a), _shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def disposable_email(address: str) -> bool:
    domain = address.rsplit("@", 1)[-1].casefold().strip()
    return domain in DISPOSABLE_DOMAINS


def flags_for(
    *,
    device_hmac: str | None,
    candidate_device_hmacs: Iterable[str],
    other_device_hmacs: Iterable[str] = (),
    duration_seconds: float | None,
    free_text: str,
    other_free_texts: Sequence[str] = (),
    contact_email: str | None = None,
) -> list[str]:
    """Codes: ``shared_device``, ``fast_response``, ``similar_answers``, ``disposable_email``."""
    flags: list[str] = []
    if device_hmac and (device_hmac in set(candidate_device_hmacs) or device_hmac in set(other_device_hmacs)):
        flags.append("shared_device")
    if duration_seconds is not None and duration_seconds < MIN_SECONDS:
        flags.append("fast_response")
    if free_text.strip() and any(
        similarity(free_text, other) >= SIMILARITY_THRESHOLD for other in other_free_texts if other.strip()
    ):
        flags.append("similar_answers")
    if contact_email and disposable_email(contact_email):
        flags.append("disposable_email")
    return flags
