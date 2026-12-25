from datetime import UTC, datetime

from tik_api.services.common import consent_retention


def test_a_consent_given_on_a_leap_day_has_an_end() -> None:
    assert consent_retention(datetime(2028, 2, 29, 9, tzinfo=UTC)) == datetime(2033, 2, 28, 9, tzinfo=UTC)
    assert consent_retention(datetime(2026, 12, 23, tzinfo=UTC)) == datetime(2031, 12, 23, tzinfo=UTC)
