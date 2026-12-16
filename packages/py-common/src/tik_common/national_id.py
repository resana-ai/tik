"""Iranian national code (کد ملی): normalisation, check digit and masking.

The check digit is verified before any Provider call (spec §3 "identity"), so a typo never costs
money and never reaches a registry. Nothing here stores or logs a code.
"""

import re

from tik_common.persian import to_latin_digits

_SEPARATORS = re.compile(r"[\s\-‌‎‏]")


def normalize_national_id(raw: str) -> str | None:
    """Ten digits (Persian digits, spaces and dashes accepted; 8-9 digits are left-padded)."""
    digits = _SEPARATORS.sub("", to_latin_digits(raw))
    if not digits.isdigit() or not 8 <= len(digits) <= 10:
        return None
    return digits.zfill(10)


def has_valid_check_digit(code: str) -> bool:
    """The official mod-11 rule; ten equal digits are never a real code."""
    if len(code) != 10 or not code.isdigit() or len(set(code)) == 1:
        return False
    total = sum(int(code[i]) * (10 - i) for i in range(9)) % 11
    check = int(code[9])
    return check == total if total < 2 else check == 11 - total


def validated_national_id(raw: str) -> str | None:
    """The normalised code when it is well formed and its check digit holds, else ``None``."""
    code = normalize_national_id(raw)
    return code if code is not None and has_valid_check_digit(code) else None


def with_check_digit(first_nine: str) -> str:
    """Complete nine digits to a valid code (used by the sandbox provider and the tests)."""
    if len(first_nine) != 9 or not first_nine.isdigit():
        raise ValueError("nine digits expected")
    total = sum(int(first_nine[i]) * (10 - i) for i in range(9)) % 11
    return first_nine + str(total if total < 2 else 11 - total)


def mask_national_id(code: str) -> str:
    """``0012345678`` → ``••••••5678`` for screens that must confirm a code without showing it."""
    return "••••••" + code[-4:]
