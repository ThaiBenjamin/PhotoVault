from datetime import datetime, timezone

import pytest

from app.dates import resolve_date_phrase

# Fixed reference "now" so date math is deterministic.
NOW = datetime(2026, 6, 18, tzinfo=timezone.utc)


def _r(phrase, **kw):
    return resolve_date_phrase(phrase, now=NOW, **kw)


def test_none_and_blank():
    assert resolve_date_phrase(None) is None
    assert resolve_date_phrase("   ") is None


def test_month_year():
    r = _r("June 2024")
    assert r.taken_after == datetime(2024, 6, 1, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2024, 7, 1, tzinfo=timezone.utc)
    assert r.label == "June 2024"


def test_bare_year():
    r = _r("2024")
    assert r.taken_after == datetime(2024, 1, 1, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2025, 1, 1, tzinfo=timezone.utc)


def test_last_summer_northern():
    r = _r("last summer")  # now = 2026-06-18 -> summer 2025
    assert r.taken_after == datetime(2025, 6, 1, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2025, 9, 1, tzinfo=timezone.utc)


def test_summer_with_year():
    r = _r("summer 2023")
    assert r.taken_after == datetime(2023, 6, 1, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2023, 9, 1, tzinfo=timezone.utc)


def test_last_winter_spans_year_boundary():
    r = _r("last winter")  # now 2026 -> winter labelled by end year 2025
    assert r.taken_after == datetime(2024, 12, 1, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2025, 3, 1, tzinfo=timezone.utc)


def test_southern_hemisphere_summer():
    r = _r("summer 2023", hemisphere="southern")  # starts Dec 2022
    assert r.taken_after == datetime(2022, 12, 1, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2023, 3, 1, tzinfo=timezone.utc)


def test_yesterday_today():
    y = _r("yesterday")
    assert y.taken_after == datetime(2026, 6, 17, tzinfo=timezone.utc)
    assert y.taken_before == datetime(2026, 6, 18, tzinfo=timezone.utc)
    t = _r("today")
    assert t.taken_after == datetime(2026, 6, 18, tzinfo=timezone.utc)


def test_last_month():
    r = _r("last month")
    assert r.taken_after == datetime(2026, 5, 1, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2026, 6, 1, tzinfo=timezone.utc)


def test_last_n_days():
    r = _r("last 7 days")
    assert r.taken_after == datetime(2026, 6, 11, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2026, 6, 19, tzinfo=timezone.utc)


def test_explicit_iso_date():
    r = _r("2024-06-15")
    assert r.taken_after == datetime(2024, 6, 15, tzinfo=timezone.utc)
    assert r.taken_before == datetime(2024, 6, 16, tzinfo=timezone.utc)


def test_unparseable_raises():
    with pytest.raises(ValueError):
        _r("sometime when the vibes were good")
