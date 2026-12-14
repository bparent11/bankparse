"""Occurrence dates of a forecast item (once, or recurring until an end date, a count, or forever)."""

import datetime as dt
from collections.abc import Iterator
from typing import Literal

from dateutil.relativedelta import relativedelta

Frequency = Literal["once", "weekly", "monthly", "quarterly", "yearly"]
FREQUENCIES: tuple[str, ...] = ("once", "weekly", "monthly", "quarterly", "yearly")


def step(frequency: str, k: int = 1) -> relativedelta:
    """``k`` periods. Months are added to the start date (not chained), so the 31st gives the last day of
    shorter months and is back to the 31st afterwards."""
    if frequency == "weekly":
        return relativedelta(weeks=k)
    if frequency == "monthly":
        return relativedelta(months=k)
    if frequency == "quarterly":
        return relativedelta(months=3 * k)
    if frequency == "yearly":
        return relativedelta(years=k)
    raise ValueError(f"not a recurring frequency: {frequency}")


def occurrence_dates(
    start: dt.date,
    frequency: str,
    until: dt.date,
    end_date: dt.date | None = None,
    occurrences: int | None = None,
) -> Iterator[dt.date]:
    """Every occurrence up to ``until`` (included)."""
    if frequency == "once":
        if start <= until:
            yield start
        return
    last = min(until, end_date) if end_date else until
    k = 0
    while occurrences is None or k < occurrences:
        day = start + step(frequency, k)
        if day > last:
            return
        yield day
        k += 1


def last_occurrence(
    start: dt.date, frequency: str, end_date: dt.date | None = None, occurrences: int | None = None
) -> dt.date | None:
    """Date of the last occurrence, or None when the item has no end."""
    if frequency == "once":
        return start
    if occurrences is not None:
        return start + step(frequency, occurrences - 1)
    if end_date is not None:
        return max(occurrence_dates(start, frequency, end_date), default=None)
    return None
