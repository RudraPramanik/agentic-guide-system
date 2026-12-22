"""Validate free-text travel dates. The model may propose; code keeps the range."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal

DateStatus = Literal["absent", "ok", "clarify"]

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_NAMED = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|"
    r"dec(?:ember)?)"
    r"(?:\s+(\d{4}))?\b",
    re.IGNORECASE,
)
_NAMED_MD = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|"
    r"dec(?:ember)?)\s+(\d{1,2})(?:st|nd|rd|th)?"
    r"(?:\s*,?\s*(\d{4}))?\b",
    re.IGNORECASE,
)
_NUMERIC = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")
_FOR_DAYS = re.compile(r"\bfor\s+(\d{1,2})\s+days?\b", re.IGNORECASE)
_NEXT_WEEKDAY = re.compile(
    r"\b(?:next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    re.IGNORECASE,
)
_RANGE_SPLIT = re.compile(r"\s+(?:to|until|through|-|–|—)\s+", re.IGNORECASE)


@dataclass(frozen=True)
class DateParseResult:
    status: DateStatus
    start: date | None = None
    end: date | None = None
    question: str | None = None

    @property
    def days(self) -> int | None:
        if self.start is None or self.end is None:
            return None
        return (self.end - self.start).days + 1


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _year_or_next(month: int, day: int, year: int | None, today: date) -> date | None:
    if year is not None:
        if year < 100:
            year += 2000
        return _safe_date(year, month, day)
    candidate = _safe_date(today.year, month, day)
    if candidate is None:
        return None
    if candidate < today:
        return _safe_date(today.year + 1, month, day)
    return candidate


def _parse_numeric_token(a: int, b: int, year_raw: str | None, today: date) -> tuple[date | None, date | None]:
    year = int(year_raw) if year_raw else None
    dmy = _year_or_next(b, a, year, today)
    mdy = _year_or_next(a, b, year, today)
    return dmy, mdy


def _extract_dates(text: str, today: date) -> tuple[list[date], bool]:
    """Return found dates and whether a numeric token was locale-ambiguous."""
    found: list[date] = []
    ambiguous = False
    consumed = text

    for match in _ISO.finditer(text):
        parsed = _safe_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if parsed is not None:
            found.append(parsed)
        consumed = consumed.replace(match.group(0), " ")

    for match in _NAMED.finditer(consumed):
        month = _MONTHS[match.group(2).lower()]
        year = int(match.group(3)) if match.group(3) else None
        parsed = _year_or_next(month, int(match.group(1)), year, today)
        if parsed is not None:
            found.append(parsed)
    for match in _NAMED_MD.finditer(consumed):
        month = _MONTHS[match.group(1).lower()]
        year = int(match.group(3)) if match.group(3) else None
        parsed = _year_or_next(month, int(match.group(2)), year, today)
        if parsed is not None:
            found.append(parsed)

    for match in _NUMERIC.finditer(consumed):
        dmy, mdy = _parse_numeric_token(
            int(match.group(1)), int(match.group(2)), match.group(3), today
        )
        if dmy is not None and mdy is not None and dmy != mdy:
            ambiguous = True
            found.append(dmy)
        elif dmy is not None:
            found.append(dmy)
        elif mdy is not None:
            found.append(mdy)

    # Deduplicate while preserving order.
    uniq: list[date] = []
    for item in found:
        if item not in uniq:
            uniq.append(item)
    return uniq, ambiguous


def _relative_start(text: str, today: date) -> date | None:
    lowered = text.lower()
    if re.search(r"\btomorrow\b", lowered):
        return today + timedelta(days=1)
    if re.search(r"\btoday\b", lowered):
        return today
    match = _NEXT_WEEKDAY.search(text)
    if match is None:
        return None
    target = _WEEKDAYS[match.group(1).lower()]
    delta = (target - today.weekday()) % 7
    if delta == 0 or "next" in lowered:
        delta = 7 if delta == 0 else delta
    return today + timedelta(days=delta)


def parse_travel_dates(
    travel_dates: str | None,
    raw_input: str | None = None,
    *,
    today: date | None = None,
) -> DateParseResult:
    """Parse date text. Empty input is absent. Unreadable supplied text clarifies."""
    today = today or date.today()
    field = (travel_dates or "").strip()
    brief = (raw_input or "").strip()
    source = field if field else ""
    if not source:
        brief_dates, brief_ambiguous = _extract_dates(brief, today)
        if not brief_dates and _relative_start(brief, today) is None:
            return DateParseResult(status="absent")
        source = brief
    dates, ambiguous = _extract_dates(source, today)
    relative = _relative_start(source, today)
    duration_match = _FOR_DAYS.search(source)
    duration = int(duration_match.group(1)) if duration_match else None

    if field:
        brief_dates, brief_ambiguous = _extract_dates(brief, today)
        if brief_dates and dates and brief_dates[0] != dates[0]:
            return DateParseResult(
                status="clarify",
                question="Those dates conflict. Which start and end dates should I use?",
            )
        if brief_ambiguous and ambiguous:
            return DateParseResult(
                status="clarify",
                question="Those numeric dates could be day/month or month/day. Which dates should I use?",
            )

    if ambiguous and not dates:
        return DateParseResult(
            status="clarify",
            question="I could not read those dates. Please give a start and end date.",
        )

    start: date | None = dates[0] if dates else relative
    end: date | None = dates[1] if len(dates) >= 2 else None
    if start is not None and end is None and duration:
        end = start + timedelta(days=duration - 1)
    if start is not None and end is None:
        end = start
    if start is None or end is None:
        if field:
            return DateParseResult(
                status="clarify",
                question="I could not read those dates. Please give a start and end date.",
            )
        return DateParseResult(status="absent")
    if end < start:
        return DateParseResult(
            status="clarify",
            question="The end date is before the start date. Which dates should I use?",
        )
    span = (end - start).days + 1
    if span > 30:
        return DateParseResult(
            status="clarify",
            question="That trip is longer than 30 days. Which dates should I use?",
        )
    if ambiguous and _numeric_conflicts_with_other_dates(source, dates, today):
        return DateParseResult(
            status="clarify",
            question="Those numeric dates could be day/month or month/day. Which dates should I use?",
        )
    return DateParseResult(status="ok", start=start, end=end)


def _numeric_conflicts_with_other_dates(
    text: str, chosen: list[date], today: date
) -> bool:
    """True when a month-day reading matches another date and day-month does not."""
    others = set(chosen[1:] if len(chosen) > 1 else [])
    if not others:
        # Also compare against named/ISO dates already chosen as start.
        others = set(chosen)
    for match in _NUMERIC.finditer(text):
        dmy, mdy = _parse_numeric_token(
            int(match.group(1)), int(match.group(2)), match.group(3), today
        )
        if dmy is None or mdy is None or dmy == mdy:
            continue
        if mdy in others and dmy not in others:
            return True
        if dmy in others and mdy not in others and mdy.month == dmy.day:
            # Day-month was preferred; a later named date matching month-day is a conflict.
            if any(item != dmy and item == mdy for item in chosen):
                return True
    return False


def iso_or_none(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


def dates_from_state(state: dict[str, Any] | None) -> tuple[date | None, date | None]:
    raw_start = (state or {}).get("start_date")
    raw_end = (state or {}).get("end_date")
    start = _coerce_iso(raw_start)
    end = _coerce_iso(raw_end)
    return start, end


def _coerce_iso(value: Any) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def month_name(month: int) -> str:
    return calendar.month_name[month]
