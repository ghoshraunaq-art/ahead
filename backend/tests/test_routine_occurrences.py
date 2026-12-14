from datetime import date, time
from types import SimpleNamespace

from app.services.routine_occurrences import generate_occurrences


def routine(**overrides):
    values = {
        "id": 1, "is_active": True, "weekdays": [0, 2, 4],
        "start_time": time(9), "end_time": time(10), "timezone": "UTC",
        "start_date": None, "end_date": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_occurrences_respect_weekdays_and_date_bounds():
    result = generate_occurrences(routine(), date(2035, 1, 1), date(2035, 1, 7))
    assert [item.local_date for item in result] == [date(2035, 1, 1), date(2035, 1, 3), date(2035, 1, 5)]


def test_inactive_and_out_of_range_routines_generate_nothing():
    assert generate_occurrences(routine(is_active=False), date(2035, 1, 1), date(2035, 1, 7)) == []
    assert generate_occurrences(routine(start_date=date(2035, 2, 1)), date(2035, 1, 1), date(2035, 1, 7)) == []


def test_dst_transition_changes_utc_offset_without_duplicate_occurrences():
    result = generate_occurrences(
        routine(weekdays=[6], start_time=time(9), timezone="America/New_York"),
        date(2035, 3, 4), date(2035, 3, 18),
    )
    assert len(result) == 3
    assert len({item.starts_at for item in result}) == 3
    assert result[0].starts_at.utcoffset().total_seconds() == 0
