"""Business days (روز کاری) for the deadlines of the spec: 5 for a candidate's explanation and for a
dispute, 7 for an HR confirmation, 20 for a university inquiry.

Thursday and Friday are the weekend here: the stricter reading gives the candidate more calendar
time. Official holidays come from Core (``/platform/v1/reference/holidays``) when it answers.
"""

from collections.abc import Collection
from datetime import date, datetime, timedelta

FIRST_YEAR, LAST_YEAR = 1900, 2200
WEEKEND = frozenset({3, 4})  # Thursday, Friday (Monday is 0)


def plausible(day: date) -> bool:
    return FIRST_YEAR <= day.year <= LAST_YEAR


def is_business_day(day: date, holidays: Collection[date] = ()) -> bool:
    return day.weekday() not in WEEKEND and day not in holidays


def add_business_days(start: datetime, days: int, holidays: Collection[date] = ()) -> datetime:
    """``start`` plus ``days`` business days, keeping the time of day."""
    current, remaining = start, days
    while remaining > 0:
        current += timedelta(days=1)
        if is_business_day(current.date(), holidays):
            remaining -= 1
    return current


def business_days_between(start: datetime, end: datetime, holidays: Collection[date] = ()) -> int:
    """Whole business days elapsed from ``start`` to ``end`` (0 when ``end`` is not later)."""
    if end <= start:
        return 0
    count, current = 0, start
    while current.date() < end.date():
        current += timedelta(days=1)
        if is_business_day(current.date(), holidays) and current <= end:
            count += 1
    return count
