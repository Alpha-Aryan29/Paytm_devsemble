"""Find the event date customers mention and work back to a booking cutoff (pure, deterministic).

Only explicit dates ("15 Dec", "12th Dec", "Dec 15", "15/12") and "next <weekday>" are read.
Loose words like "kal" are skipped on purpose: in the demo chat "Sizes kal bhejta hu" means
"I'll send sizes tomorrow", not an event date. Festival names are skipped because their
dates move every year. A wrong date here would close bookings at the wrong time.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Iterable, Optional, Tuple

PROCUREMENT_DAYS = 2  # blank stock + print supplies

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}

_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sept|sep|oct|nov|dec)[a-z]*\.?"
_DAY_MON = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?{_MON}(?!\w)", re.I)
_MON_DAY = re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", re.I)
# dd/mm[/yy] only: "." and "-" would turn "5.5 inch" or "1-2 days" into dates.
_NUMERIC = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{2}|\d{4}))?(?![\d/])")
_NEXT_WEEKDAY = re.compile(r"\bnext\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)


def _make(day: int, month: int, today: date, year: Optional[int] = None) -> Optional[date]:
    try:
        if year is not None:
            return date(year if year > 100 else 2000 + year, month, day)
        d = date(today.year, month, day)
    except ValueError:
        return None
    return d if d >= today else _make(day, month, today, today.year + 1)  # a past date means next year


def parse_event_dates(text: str, today: date) -> list[date]:
    if not text:
        return []
    found: list[date] = []
    for m in _DAY_MON.finditer(text):
        found.append(_make(int(m.group(1)), MONTHS[m.group(2).lower()], today))
    for m in _MON_DAY.finditer(text):
        found.append(_make(int(m.group(2)), MONTHS[m.group(1).lower()], today))
    for m in _NUMERIC.finditer(text):
        day, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:  # Indian dd/mm order
            found.append(_make(day, month, today, int(m.group(3)) if m.group(3) else None))
    for m in _NEXT_WEEKDAY.finditer(text):
        ahead = (WEEKDAYS[m.group(1).lower()] - today.weekday()) % 7 or 7
        found.append(today + timedelta(days=ahead))
    return sorted({d for d in found if d is not None and d >= today})


@dataclass(frozen=True)
class MainEvent:
    event_date: date
    units: int  # units asked for by the enquiries that mention this date
    other_dates: tuple  # other dates customers mentioned (different events)


def main_event(enquiries: Iterable[Tuple[Iterable[Optional[str]], Optional[int]]], today: date) -> Optional[MainEvent]:
    """Different customers mean different events, so dates are not merged.

    Each enquiry votes for its own earliest date with its quantity; the date with the most units
    is the main event (ties -> the earlier date). Enquiries without a quantity count as 1 unit.
    """
    units_by_date: Dict[date, int] = {}
    for texts, qty in enquiries:
        dates = [d for t in texts for d in parse_event_dates(t or "", today)]
        if dates:
            d = min(dates)
            units_by_date[d] = units_by_date.get(d, 0) + max(1, int(qty or 1))
    if not units_by_date:
        return None
    best = min(units_by_date, key=lambda d: (-units_by_date[d], d))
    return MainEvent(best, units_by_date[best], tuple(sorted(d for d in units_by_date if d != best)))


@dataclass(frozen=True)
class Cutoff:
    event_date: date
    cutoff_date: date
    production_days: int
    procurement_days: int
    feasible: bool
    note: str


def suggest_cutoff(event_date: date, target_units: int, capacity_per_day: int, today: date,
                   procurement_days: int = PROCUREMENT_DAYS) -> Cutoff:
    """cutoff = event - ceil(units / capacity) production days - procurement days."""
    cap = max(1, int(capacity_per_day or 1))
    units = max(1, int(target_units or 1))
    production_days = -(-units // cap)  # ceil, integers only
    cutoff = event_date - timedelta(days=production_days + procurement_days)
    feasible = cutoff > today
    note = (
        f"Close bookings by {cutoff:%d %b}: {production_days} day(s) to print {units} units "
        f"+ {procurement_days} day(s) for stock, before the {event_date:%d %b} event."
        if feasible else
        f"Too tight: the {event_date:%d %b} event needs {production_days + procurement_days} day(s) of "
        f"stock and printing, so bookings would have had to close by {cutoff:%d %b}."
    )
    return Cutoff(event_date, cutoff, production_days, procurement_days, feasible, note)
