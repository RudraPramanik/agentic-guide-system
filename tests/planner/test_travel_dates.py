"""Free-text travel date validation."""

from __future__ import annotations

from datetime import date

from src.planner.travel_dates import parse_travel_dates


TODAY = date(2026, 12, 22)


def test_empty_dates_are_absent() -> None:
    result = parse_travel_dates(None, "3 days in the hills", today=TODAY)
    assert result.status == "absent"


def test_named_month_range() -> None:
    result = parse_travel_dates(
        "12 January 2027 to 15 January 2027",
        "hills and food",
        today=TODAY,
    )
    assert result.status == "ok"
    assert result.start == date(2027, 1, 12)
    assert result.end == date(2027, 1, 15)
    assert result.days == 4


def test_unreadable_supplied_dates_clarify() -> None:
    result = parse_travel_dates("sometime soon maybe", "hills", today=TODAY)
    assert result.status == "clarify"
    assert result.question


def test_day_month_preferred_for_numeric_dates() -> None:
    result = parse_travel_dates("05/06/2027 to 08/06/2027", "hills", today=TODAY)
    assert result.status == "ok"
    assert result.start == date(2027, 6, 5)
    assert result.end == date(2027, 6, 8)


def test_relative_start_plus_length() -> None:
    result = parse_travel_dates("tomorrow for 3 days", "hills", today=TODAY)
    assert result.status == "ok"
    assert result.start == date(2026, 12, 23)
    assert result.end == date(2026, 12, 25)
