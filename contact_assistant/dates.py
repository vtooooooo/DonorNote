"""Resolve follow-up date phrases against the meeting date. Deterministic, no dependencies."""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
WEEKDAYS = {d.lower(): i for i, d in enumerate(calendar.day_name)}
NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}

MONTH_DAY = re.compile(r"\b(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?\b", re.I)
ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
SLASH = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
RELATIVE = re.compile(r"\b(?:in|within)\s+(a|an|one|two|three|four|five|six|\d+)\s+(day|week|month)s?\b", re.I)
NEXT_WEEK = re.compile(r"\bnext week\b", re.I)
# "follow up in March": month name with no day, only after a follow-up verb. Resolves to the 1st.
MONTH_ONLY = re.compile(r"\b(?:follow[- ]?up|check in|touch base|reconnect|call|meet|visit)\w*\b[^.]{0,30}?\b(?:in|by|during|early|mid|late)\s+(?:-\s*)?("
                        + "|".join(m.lower() for m in calendar.month_name if m) + r")\b(?!\s+\d)", re.I)
BY_WEEKDAY = re.compile(r"\b(?:by|on|this|next)\s+(" + "|".join(WEEKDAYS) + r")\b", re.I)

# Patterns that are dates but describe the past or are too vague to schedule ("next month").
ALL_PATTERNS = (MONTH_DAY, ISO, SLASH, RELATIVE, NEXT_WEEK, BY_WEEKDAY, MONTH_ONLY)


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _resolve(match: re.Match, pattern: re.Pattern, base: date) -> date | None:
    try:
        if pattern is MONTH_DAY:
            month = MONTHS[match.group(1).lower()]
            year = int(match.group(3)) if match.group(3) else base.year
            d = date(year, month, int(match.group(2)))
            if not match.group(3) and d < base:  # "January 5" said in December means next year
                d = date(year + 1, month, d.day)
            return d
        if pattern is ISO:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if pattern is SLASH:
            return date(int(match.group(3)), int(match.group(1)), int(match.group(2)))
        if pattern is RELATIVE:
            raw = match.group(1).lower()
            n = int(raw) if raw.isdigit() else NUMBERS[raw]
            unit = match.group(2).lower()
            if unit == "day":
                return base + timedelta(days=n)
            if unit == "week":
                return base + timedelta(weeks=n)
            return add_months(base, n)
        if pattern is NEXT_WEEK:
            return base + timedelta(days=7)
        if pattern is MONTH_ONLY:
            month = MONTHS[match.group(1).lower()]
            year = base.year if month > base.month else base.year + 1
            return date(year, month, 1)
        if pattern is BY_WEEKDAY:
            target = WEEKDAYS[match.group(1).lower()]
            ahead = (target - base.weekday()) % 7 or 7
            return base + timedelta(days=ahead)
    except ValueError:
        return None
    return None


def find_follow_up(text: str, base: date) -> date | None:
    """Return the last future date mentioned in the text, or None.

    The last one is used because contact reports usually end with the agreed next step.
    Past dates (e.g. "passed away in January") and vague phrases ("next month",
    "in the fall") are ignored on purpose: a reviewer should set those.
    """
    found: list[tuple[int, date]] = []
    for pattern in ALL_PATTERNS:
        for m in pattern.finditer(text):
            d = _resolve(m, pattern, base)
            if d and d > base:
                found.append((m.start(), d))
    return max(found)[1] if found else None


def strip_dates(text: str) -> str:
    """Remove date expressions so their years aren't mistaken for class years."""
    for pattern in (MONTH_DAY, ISO, SLASH):
        text = pattern.sub(" ", text)
    return text
