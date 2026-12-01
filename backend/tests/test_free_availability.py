from datetime import date, datetime, time, timezone

import pytest
from sqlalchemy import create_engine, event as sqlalchemy_event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Event, User, UserAvailabilityWindow
from app.services.free_availability import calculate_free_intervals


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @sqlalchemy_event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )
    session = testing_session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def utc(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def add_user(db, *, user_id=1, timezone_name="UTC"):
    user = User(
        id=user_id,
        name=f"User {user_id}",
        email=f"free-{user_id}@example.com",
        timezone=timezone_name,
    )
    db.add(user)
    db.flush()
    return user


def add_window(db, *, weekday, start, end, user_id=1):
    db.add(UserAvailabilityWindow(
        user_id=user_id,
        weekday=weekday,
        start_time=start,
        end_time=end,
    ))


def add_event(db, *, starts_at, ends_at=None, user_id=1):
    db.add(Event(
        user_id=user_id,
        title="Test event",
        starts_at=starts_at,
        ends_at=ends_at,
    ))


def calculate(db, target_date=date(2026, 6, 1), user_id=1):
    return calculate_free_intervals(db, user_id=user_id, target_date=target_date)


def pairs(intervals):
    return [(item.starts_at, item.ends_at) for item in intervals]


def test_one_window_no_events(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    db.commit()

    assert pairs(calculate(db)) == [(utc(2026, 6, 1, 9), utc(2026, 6, 1, 12))]


def test_multiple_windows(db):
    add_user(db)
    add_window(db, weekday=0, start=time(8), end=time(10))
    add_window(db, weekday=0, start=time(13), end=time(15))
    db.commit()

    assert pairs(calculate(db)) == [
        (utc(2026, 6, 1, 8), utc(2026, 6, 1, 10)),
        (utc(2026, 6, 1, 13), utc(2026, 6, 1, 15)),
    ]


def test_event_entirely_inside_window(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    add_event(db, starts_at=utc(2026, 6, 1, 10), ends_at=utc(2026, 6, 1, 11))
    db.commit()

    assert pairs(calculate(db)) == [
        (utc(2026, 6, 1, 9), utc(2026, 6, 1, 10)),
        (utc(2026, 6, 1, 11), utc(2026, 6, 1, 12)),
    ]


@pytest.mark.parametrize(
    ("event_start", "event_end", "expected"),
    [
        (
            utc(2026, 6, 1, 8), utc(2026, 6, 1, 10),
            [(utc(2026, 6, 1, 10), utc(2026, 6, 1, 12))],
        ),
        (
            utc(2026, 6, 1, 11), utc(2026, 6, 1, 13),
            [(utc(2026, 6, 1, 9), utc(2026, 6, 1, 11))],
        ),
    ],
)
def test_event_overlaps_beginning_or_end(db, event_start, event_end, expected):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    add_event(db, starts_at=event_start, ends_at=event_end)
    db.commit()

    assert pairs(calculate(db)) == expected


def test_event_covers_entire_window(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    add_event(db, starts_at=utc(2026, 6, 1, 8), ends_at=utc(2026, 6, 1, 13))
    db.commit()

    assert calculate(db) == []


def test_multiple_overlapping_events(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(17))
    add_event(db, starts_at=utc(2026, 6, 1, 10), ends_at=utc(2026, 6, 1, 13))
    add_event(db, starts_at=utc(2026, 6, 1, 12), ends_at=utc(2026, 6, 1, 14))
    add_event(db, starts_at=utc(2026, 6, 1, 15), ends_at=utc(2026, 6, 1, 16))
    db.commit()

    assert pairs(calculate(db)) == [
        (utc(2026, 6, 1, 9), utc(2026, 6, 1, 10)),
        (utc(2026, 6, 1, 14), utc(2026, 6, 1, 15)),
        (utc(2026, 6, 1, 16), utc(2026, 6, 1, 17)),
    ]


def test_events_outside_availability_windows(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    add_event(db, starts_at=utc(2026, 6, 1, 7), ends_at=utc(2026, 6, 1, 8))
    add_event(db, starts_at=utc(2026, 6, 1, 13), ends_at=utc(2026, 6, 1, 14))
    db.commit()

    assert pairs(calculate(db)) == [(utc(2026, 6, 1, 9), utc(2026, 6, 1, 12))]


def test_point_events_have_no_duration(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    add_event(db, starts_at=utc(2026, 6, 1, 10), ends_at=None)
    db.commit()

    assert pairs(calculate(db)) == [(utc(2026, 6, 1, 9), utc(2026, 6, 1, 12))]


def test_utc_conversion_for_non_utc_timezone(db):
    add_user(db, timezone_name="America/Los_Angeles")
    add_window(db, weekday=0, start=time(9), end=time(12))
    db.commit()

    assert pairs(calculate(db)) == [
        (utc(2026, 6, 1, 16), utc(2026, 6, 1, 19)),
    ]


def test_nonexistent_dst_local_times_are_skipped(db):
    add_user(db, timezone_name="America/New_York")
    add_window(db, weekday=6, start=time(2, 30), end=time(3, 30))
    db.commit()

    assert calculate(db, date(2026, 3, 8)) == []


def test_ambiguous_dst_start_uses_later_and_end_uses_earlier(db):
    add_user(db, timezone_name="America/New_York")
    add_window(db, weekday=6, start=time(1, 30), end=time(2, 30))
    db.commit()

    assert pairs(calculate(db, date(2026, 11, 1))) == [
        (utc(2026, 11, 1, 6, 30), utc(2026, 11, 1, 7, 30)),
    ]


def test_ambiguous_dst_end_uses_earlier(db):
    add_user(db, timezone_name="America/New_York")
    add_window(db, weekday=6, start=time(0), end=time(1, 30))
    db.commit()

    assert pairs(calculate(db, date(2026, 11, 1))) == [
        (utc(2026, 11, 1, 4), utc(2026, 11, 1, 5, 30)),
    ]


def test_ambiguous_boundaries_can_produce_negative_interval_and_are_skipped(db):
    add_user(db, timezone_name="America/New_York")
    add_window(db, weekday=6, start=time(1, 30), end=time(1, 45))
    db.commit()

    assert calculate(db, date(2026, 11, 1)) == []


def test_multiple_dates_and_weekday_selection(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(10))
    add_window(db, weekday=1, start=time(11), end=time(12))
    db.commit()

    assert pairs(calculate(db, date(2026, 6, 1))) == [
        (utc(2026, 6, 1, 9), utc(2026, 6, 1, 10)),
    ]
    assert pairs(calculate(db, date(2026, 6, 2))) == [
        (utc(2026, 6, 2, 11), utc(2026, 6, 2, 12)),
    ]
    assert calculate(db, date(2026, 6, 3)) == []


def test_cross_user_isolation(db):
    add_user(db, timezone_name="UTC")
    add_user(db, user_id=2, timezone_name="UTC")
    add_window(db, weekday=0, start=time(9), end=time(12), user_id=1)
    add_window(db, weekday=0, start=time(14), end=time(16), user_id=2)
    add_event(db, starts_at=utc(2026, 6, 1, 10), ends_at=utc(2026, 6, 1, 11), user_id=2)
    db.commit()

    assert pairs(calculate(db, user_id=1)) == [(utc(2026, 6, 1, 9), utc(2026, 6, 1, 12))]


def test_event_ending_at_window_start_does_not_reduce_availability(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    add_event(db, starts_at=utc(2026, 6, 1, 8), ends_at=utc(2026, 6, 1, 9))
    db.commit()

    assert pairs(calculate(db)) == [(utc(2026, 6, 1, 9), utc(2026, 6, 1, 12))]


def test_event_beginning_at_window_end_does_not_reduce_availability(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    add_event(db, starts_at=utc(2026, 6, 1, 12), ends_at=utc(2026, 6, 1, 13))
    db.commit()

    assert pairs(calculate(db)) == [(utc(2026, 6, 1, 9), utc(2026, 6, 1, 12))]


def test_naive_event_timestamp_is_treated_as_utc(db):
    add_user(db)
    add_window(db, weekday=0, start=time(9), end=time(12))
    add_event(
        db,
        starts_at=datetime(2026, 6, 1, 10),
        ends_at=datetime(2026, 6, 1, 11),
    )
    db.commit()

    assert pairs(calculate(db)) == [
        (utc(2026, 6, 1, 9), utc(2026, 6, 1, 10)),
        (utc(2026, 6, 1, 11), utc(2026, 6, 1, 12)),
    ]


def test_ambiguous_midnight_boundary_uses_later_start_occurrence(db):
    add_user(db, timezone_name="America/Havana")
    add_window(db, weekday=6, start=time(0, 30), end=time(1, 30))
    db.commit()

    assert pairs(calculate(db, date(2026, 11, 1))) == [
        (utc(2026, 11, 1, 5, 30), utc(2026, 11, 1, 6, 30)),
    ]


def test_nonexistent_midnight_preserves_the_local_calendar_date(db):
    add_user(db, timezone_name="America/Sao_Paulo")
    add_window(db, weekday=6, start=time(1), end=time(2))
    db.commit()

    assert pairs(calculate(db, date(2018, 11, 4))) == [
        (utc(2018, 11, 4, 3), utc(2018, 11, 4, 4)),
    ]


def test_empty_availability_and_empty_events(db):
    add_user(db)
    db.commit()

    assert calculate(db) == []
