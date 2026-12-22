
from datetime import date, time, datetime, timezone
from types import SimpleNamespace

from app.services.routine_occurrences import generate_occurrences


def routine(**overrides):
    values = {
        "id": 1,
        "is_active": True,
        "weekdays": [0, 2, 4],
        "start_time": time(9),
        "end_time": time(10),
        "timezone": "UTC",
        "start_date": None,
        "end_date": None,
        "recurrence_rule": "weekly",
        "created_at": datetime(
            2035, 1, 1, 8, 0, tzinfo=timezone.utc
        ),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_occurrences_respect_weekdays_and_date_bounds():
    result = generate_occurrences(
        routine(),
        date(2035, 1, 1),
        date(2035, 1, 7),
    )

    assert [item.local_date for item in result] == [
        date(2035, 1, 1),
        date(2035, 1, 3),
        date(2035, 1, 5),
    ]


def test_inactive_and_out_of_range_routines_generate_nothing():
    assert generate_occurrences(
        routine(is_active=False),
        date(2035, 1, 1),
        date(2035, 1, 7),
    ) == []

    assert generate_occurrences(
        routine(start_date=date(2035, 2, 1)),
        date(2035, 1, 1),
        date(2035, 1, 7),
    ) == []


def test_biweekly_recurrence_generates_every_two_weeks():
    result = generate_occurrences(
        routine(
            recurrence_rule="biweekly",
            weekdays=[0],
            start_date=date(2035, 1, 1),
        ),
        date(2035, 1, 1),
        date(2035, 1, 29),
    )

    assert [item.local_date for item in result] == [
        date(2035, 1, 1),
        date(2035, 1, 15),
        date(2035, 1, 29),
    ]


def test_biweekly_recurrence_remains_stable_across_windows():
    recurring = routine(
        recurrence_rule="biweekly",
        weekdays=[0],
        start_date=date(2035, 1, 1),
    )

    first = generate_occurrences(
        recurring,
        date(2035, 1, 1),
        date(2035, 1, 14),
    )

    second = generate_occurrences(
        recurring,
        date(2035, 1, 15),
        date(2035, 1, 29),
    )

    assert [item.local_date for item in first] == [
        date(2035, 1, 1)
    ]

    assert [item.local_date for item in second] == [
        date(2035, 1, 15),
        date(2035, 1, 29),
    ]


def test_monthly_recurrence_generates_on_anchor_day():
    result = generate_occurrences(
        routine(
            recurrence_rule="monthly",
            weekdays=[],
            start_date=date(2035, 1, 15),
        ),
        date(2035, 1, 1),
        date(2035, 3, 31),
    )

    assert [item.local_date for item in result] == [
        date(2035, 1, 15),
        date(2035, 2, 15),
        date(2035, 3, 15),
    ]


def test_monthly_recurrence_uses_creation_date_when_no_start_date():
    result = generate_occurrences(
        routine(
            recurrence_rule="monthly",
            weekdays=[],
            created_at=datetime(
                2035, 1, 15, 8, 0, tzinfo=timezone.utc
            ),
        ),
        date(2035, 1, 1),
        date(2035, 3, 31),
    )

    assert [item.local_date for item in result] == [
        date(2035, 1, 15),
        date(2035, 2, 15),
        date(2035, 3, 15),
    ]


def test_dst_transition_changes_utc_offset_without_duplicate_occurrences():
    result = generate_occurrences(
        routine(
            weekdays=[6],
            start_time=time(9),
            timezone="America/New_York",
        ),
        date(2035, 3, 4),
        date(2035, 3, 18),
    )

    assert len(result) == 3
    assert len({item.starts_at for item in result}) == 3
    assert result[0].starts_at.utcoffset().total_seconds() == 0
