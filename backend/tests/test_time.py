from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.time import local_day_utc_bounds


UTC = timezone.utc


def utc(year, month, day, hour):
    return datetime(year, month, day, hour, tzinfo=UTC)


def test_local_day_utc_bounds_for_ordinary_date():
    start, end = local_day_utc_bounds(
        date(2026, 6, 1),
        ZoneInfo("America/Los_Angeles"),
    )

    assert start == utc(2026, 6, 1, 7)
    assert end == utc(2026, 6, 2, 7)
    assert end - start == timedelta(hours=24)


def test_local_day_utc_bounds_for_spring_dst_transition():
    start, end = local_day_utc_bounds(
        date(2027, 3, 14),
        ZoneInfo("America/Los_Angeles"),
    )

    assert start == utc(2027, 3, 14, 8)
    assert end == utc(2027, 3, 15, 7)
    assert end - start == timedelta(hours=23)


def test_local_day_utc_bounds_for_fall_dst_transition():
    start, end = local_day_utc_bounds(
        date(2026, 11, 1),
        ZoneInfo("America/Los_Angeles"),
    )

    assert start == utc(2026, 11, 1, 7)
    assert end == utc(2026, 11, 2, 8)
    assert end - start == timedelta(hours=25)


def test_ambiguous_midnight_uses_later_start_and_earlier_end():
    zone = ZoneInfo("America/Havana")
    ambiguous_date = date(2026, 11, 1)

    start, end = local_day_utc_bounds(ambiguous_date, zone)
    previous_start, previous_end = local_day_utc_bounds(
        date(2026, 10, 31),
        zone,
    )

    assert start == utc(2026, 11, 1, 5)
    assert end == utc(2026, 11, 2, 5)
    assert previous_start == utc(2026, 10, 31, 4)
    assert previous_end == utc(2026, 11, 1, 4)


def test_nonexistent_midnight_uses_first_valid_instant_on_local_date():
    start, end = local_day_utc_bounds(
        date(2018, 11, 4),
        ZoneInfo("America/Sao_Paulo"),
    )

    assert start == utc(2018, 11, 4, 3)
    assert start.astimezone(ZoneInfo("America/Sao_Paulo")).hour == 1
    assert end == utc(2018, 11, 5, 2)
    assert end - start == timedelta(hours=23)
