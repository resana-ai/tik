import pytest

from tik_common.national_id import (
    has_valid_check_digit,
    mask_national_id,
    normalize_national_id,
    validated_national_id,
    with_check_digit,
)


@pytest.mark.parametrize("code", ["0499370899", "0013542419", "1111111118" if False else "0084575948"])
def test_known_valid_codes(code: str) -> None:
    assert has_valid_check_digit(code)


@pytest.mark.parametrize("code", ["1234567890", "0499370898", "1111111111", "0000000000", "12345"])
def test_invalid_codes(code: str) -> None:
    assert not has_valid_check_digit(code)


def test_normalisation_accepts_persian_digits_separators_and_short_codes() -> None:
    assert normalize_national_id("۰۴۹۹-۳۷۰۸۹۹") == "0499370899"
    assert normalize_national_id("499370899") == "0499370899"
    assert normalize_national_id("12") is None
    assert normalize_national_id("abcdefghij") is None
    assert validated_national_id("۰۴۹۹ ۳۷۰ ۸۹۹") == "0499370899"
    assert validated_national_id("0499370898") is None


def test_with_check_digit_round_trips() -> None:
    for first in ("123456789", "000000012", "987654321", "010203040"):
        assert has_valid_check_digit(with_check_digit(first)) or len(set(first + "0")) == 1
    with pytest.raises(ValueError):
        with_check_digit("12")


def test_mask_shows_only_the_last_four() -> None:
    assert mask_national_id("0499370899") == "••••••0899"
