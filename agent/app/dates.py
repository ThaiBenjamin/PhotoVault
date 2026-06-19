"""Natural-language date resolution.

Converts a free-text `date_phrase` (e.g. "last summer", "June 2024", "yesterday")
into a concrete [taken_after, taken_before) ISO range. Date math lives here —
NOT in the LLM — so results are deterministic and testable. The reference "now"
is injectable for that reason.

Ranges are half-open: `taken_after` inclusive, `taken_before` exclusive, both in
UTC. Immich's metadata/smart search use `takenAfter` / `takenBefore` filters.
"""

from __future__ import annotations

import calendar
import re
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from dateutil import parser as du_parser
from dateutil.relativedelta import relativedelta

from .schemas import ResolvedDateRange

Hemisphere = Literal["northern", "southern"]

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})

# Meteorological season start months (northern hemisphere). Southern is offset +6.
_SEASON_START_MONTH_N = {"winter": 12, "spring": 3, "summer": 6, "fall": 9, "autumn": 9}


def _utc(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, tzinfo=timezone.utc)


def _month_range(year: int, month: int) -> tuple[datetime, datetime]:
    start = _utc(year, month, 1)
    return start, start + relativedelta(months=1)


def _season_range(season: str, year: int, hemisphere: Hemisphere) -> tuple[datetime, datetime]:
    start_month = _SEASON_START_MONTH_N[season]
    if hemisphere == "southern":
        start_month = ((start_month - 1 + 6) % 12) + 1
    # Winter (Dec) starts in the prior calendar year relative to its label year.
    start_year = year
    if start_month == 12:
        start_year = year - 1
    start = _utc(start_year, start_month, 1)
    return start, start + relativedelta(months=3)


def resolve_date_phrase(
    phrase: Optional[str],
    *,
    now: Optional[datetime] = None,
    hemisphere: Hemisphere = "northern",
) -> Optional[ResolvedDateRange]:
    """Resolve a natural date phrase to a concrete UTC range, or None if absent.

    Raises ValueError if a phrase is given but cannot be understood, so callers
    can fail closed and ask the user to clarify.
    """
    if not phrase or not phrase.strip():
        return None

    text = phrase.strip().lower()
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    today = _utc(now.year, now.month, now.day)

    def out(after: datetime, before: datetime, label: str) -> ResolvedDateRange:
        return ResolvedDateRange(taken_after=after, taken_before=before, label=label)

    # --- relative day windows ---
    if text in ("today", "this date"):
        return out(today, today + timedelta(days=1), "today")
    if text == "yesterday":
        return out(today - timedelta(days=1), today, "yesterday")
    if text in ("this week",):
        start = today - timedelta(days=now.weekday())
        return out(start, start + timedelta(days=7), "this week")
    if text in ("last week",):
        start = today - timedelta(days=now.weekday() + 7)
        return out(start, start + timedelta(days=7), "last week")
    if text in ("this month",):
        a, b = _month_range(now.year, now.month)
        return out(a, b, "this month")
    if text in ("last month",):
        ref = today - relativedelta(months=1)
        a, b = _month_range(ref.year, ref.month)
        return out(a, b, "last month")
    if text in ("this year",):
        return out(_utc(now.year, 1, 1), _utc(now.year + 1, 1, 1), str(now.year))
    if text in ("last year",):
        return out(_utc(now.year - 1, 1, 1), _utc(now.year, 1, 1), str(now.year - 1))

    # --- "last N days/weeks/months/years" ---
    m = re.fullmatch(r"(?:in\s+)?(?:the\s+)?(?:last|past)\s+(\d+)\s+(day|week|month|year)s?", text)
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        delta = {
            "day": timedelta(days=n),
            "week": timedelta(weeks=n),
            "month": relativedelta(months=n),
            "year": relativedelta(years=n),
        }[unit]
        return out(today - delta, today + timedelta(days=1), f"last {n} {unit}s")

    # --- seasons: "summer", "last summer", "summer 2023", "this winter" ---
    season_m = re.search(r"\b(winter|spring|summer|fall|autumn)\b", text)
    if season_m:
        season = season_m.group(1)
        year_m = re.search(r"\b(19|20)\d{2}\b", text)
        if year_m:
            year = int(year_m.group(0))
        elif "last" in text or "past" in text:
            year = now.year - 1
        else:
            year = now.year
        a, b = _season_range(season, year, hemisphere)
        canonical = "fall" if season == "autumn" else season
        # Label winter by the year it ends in; other seasons by their start year.
        label_year = b.year if canonical == "winter" else a.year
        return out(a, b, f"{canonical} {label_year}")

    # --- "Month Year" / "Month" (current year) ---
    for word in re.findall(r"[a-z]{3,9}", text):
        if word in MONTHS:
            month = MONTHS[word]
            year_m = re.search(r"\b(19|20)\d{2}\b", text)
            year = int(year_m.group(0)) if year_m else now.year
            a, b = _month_range(year, month)
            return out(a, b, f"{calendar.month_name[month]} {year}")

    # --- bare year: "2024", "in 2024" ---
    year_only = re.fullmatch(r"(?:in\s+)?((?:19|20)\d{2})", text)
    if year_only:
        year = int(year_only.group(1))
        return out(_utc(year, 1, 1), _utc(year + 1, 1, 1), str(year))

    # --- explicit single date, e.g. "2024-06-15", "June 15 2024", "6/15/2024" ---
    try:
        dt = du_parser.parse(phrase, default=_utc(now.year, 1, 1))
        day_start = _utc(dt.year, dt.month, dt.day)
        return out(day_start, day_start + timedelta(days=1), day_start.date().isoformat())
    except (ValueError, OverflowError):
        pass

    raise ValueError(f"Could not understand date phrase: {phrase!r}")
