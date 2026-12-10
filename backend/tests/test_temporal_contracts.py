from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.schemas.event import EventCreate, EventResponse, EventUpdate
from app.schemas.reminder import ReminderCreate, ReminderUpdate
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate


UTC = timezone.utc
OFFSET = timezone(timedelta(hours=5, minutes=30))


def test_task_due_at_rejects_naive_values_on_create_and_update():
    with pytest.raises(ValidationError, match="due_at must include timezone"):
        TaskCreate(title="Task", due_at=datetime(2035, 1, 1, 12))

    with pytest.raises(ValidationError, match="due_at must include timezone"):
        TaskUpdate(due_at=datetime(2035, 1, 1, 12))


def test_task_due_at_normalizes_aware_values_to_utc():
    local_due_at = datetime(2035, 1, 1, 12, tzinfo=OFFSET)
    expected_utc = datetime(2035, 1, 1, 6, 30, tzinfo=UTC)

    created = TaskCreate(title="Task", due_at=local_due_at)
    updated = TaskUpdate(due_at=local_due_at)

    assert created.due_at == expected_utc
    assert created.due_at.utcoffset() == timedelta(0)
    assert updated.due_at == expected_utc
    assert updated.due_at.utcoffset() == timedelta(0)


def test_task_due_at_null_clears_and_omission_is_noop():
    cleared = TaskUpdate(due_at=None)
    omitted = TaskUpdate(title="Renamed")

    assert cleared.model_dump(exclude_unset=True) == {"due_at": None}
    assert "due_at" not in omitted.model_dump(exclude_unset=True)
    assert TaskCreate(title="No deadline", due_at=None).due_at is None


def test_event_create_rejects_naive_start_and_end():
    with pytest.raises(ValidationError, match="starts_at must include timezone"):
        EventCreate(title="Event", starts_at=datetime(2035, 1, 1, 12))

    with pytest.raises(ValidationError, match="ends_at must include timezone"):
        EventCreate(
            title="Event",
            starts_at=datetime(2035, 1, 1, 12, tzinfo=UTC),
            ends_at=datetime(2035, 1, 1, 13),
        )


def test_event_create_normalizes_aware_values_and_allows_point_event():
    event = EventCreate(
        title="Event",
        starts_at=datetime(2035, 1, 1, 12, tzinfo=OFFSET),
        ends_at=datetime(2035, 1, 1, 13, tzinfo=OFFSET),
    )
    point_event = EventCreate(
        title="Point event",
        starts_at=datetime(2035, 1, 1, 12, tzinfo=OFFSET),
        ends_at=None,
    )

    assert event.starts_at == datetime(2035, 1, 1, 6, 30, tzinfo=UTC)
    assert event.ends_at == datetime(2035, 1, 1, 7, 30, tzinfo=UTC)
    assert event.starts_at.utcoffset() == event.ends_at.utcoffset() == timedelta(0)
    assert point_event.ends_at is None


def test_event_update_rejects_naive_datetimes_and_explicit_null_start():
    with pytest.raises(ValidationError, match="starts_at must include timezone"):
        EventUpdate(starts_at=datetime(2035, 1, 1, 12))

    with pytest.raises(ValidationError, match="ends_at must include timezone"):
        EventUpdate(ends_at=datetime(2035, 1, 1, 13))

    with pytest.raises(ValidationError, match="starts_at cannot be null"):
        EventUpdate(starts_at=None)


def test_event_update_normalizes_values_and_preserves_omission_and_point_end():
    update = EventUpdate(starts_at=datetime(2035, 1, 1, 12, tzinfo=OFFSET))
    clear_end = EventUpdate(ends_at=None)
    omitted = EventUpdate(title="Renamed")

    assert update.starts_at == datetime(2035, 1, 1, 6, 30, tzinfo=UTC)
    assert update.starts_at.utcoffset() == timedelta(0)
    assert update.model_dump(exclude_unset=True) == {
        "starts_at": datetime(2035, 1, 1, 6, 30, tzinfo=UTC)
    }
    assert clear_end.model_dump(exclude_unset=True) == {"ends_at": None}
    assert "starts_at" not in omitted.model_dump(exclude_unset=True)
    assert "ends_at" not in omitted.model_dump(exclude_unset=True)


def test_reminder_rejects_naive_datetimes_on_create_and_update():
    with pytest.raises(ValidationError, match="remind_at must include timezone"):
        ReminderCreate(title="Reminder", remind_at=datetime(2035, 1, 1, 12))

    with pytest.raises(ValidationError, match="remind_at must include timezone"):
        ReminderUpdate(remind_at=datetime(2035, 1, 1, 12))


def test_reminder_normalizes_aware_datetimes_to_utc():
    local_remind_at = datetime(2035, 1, 1, 12, tzinfo=OFFSET)
    expected_utc = datetime(2035, 1, 1, 6, 30, tzinfo=UTC)

    created = ReminderCreate(title="Reminder", remind_at=local_remind_at)
    updated = ReminderUpdate(remind_at=local_remind_at)

    assert created.remind_at == expected_utc
    assert created.remind_at.utcoffset() == timedelta(0)
    assert updated.remind_at == expected_utc
    assert updated.remind_at.utcoffset() == timedelta(0)


def test_reminder_update_rejects_explicit_null_but_omission_is_noop():
    with pytest.raises(ValidationError, match="remind_at cannot be null"):
        ReminderUpdate(remind_at=None)

    omitted = ReminderUpdate(title="Renamed")
    assert "remind_at" not in omitted.model_dump(exclude_unset=True)


def test_response_timestamps_are_aware_utc_for_sqlite_and_offset_values():
    naive_sqlite_timestamp = datetime(2035, 1, 1, 12)
    event = EventResponse(
        id=1,
        user_id=2,
        title="Event",
        description=None,
        starts_at=naive_sqlite_timestamp,
        ends_at=datetime(2035, 1, 1, 13, tzinfo=OFFSET),
        created_at=naive_sqlite_timestamp,
    )
    task = TaskResponse(
        id=3,
        user_id=2,
        title="Task",
        description=None,
        status="pending",
        priority="normal",
        due_at=naive_sqlite_timestamp,
        estimated_duration_minutes=None,
        created_at=naive_sqlite_timestamp,
    )

    assert event.starts_at == datetime(2035, 1, 1, 12, tzinfo=UTC)
    assert event.ends_at == datetime(2035, 1, 1, 7, 30, tzinfo=UTC)
    assert event.created_at == datetime(2035, 1, 1, 12, tzinfo=UTC)
    assert task.due_at == datetime(2035, 1, 1, 12, tzinfo=UTC)
    assert task.created_at == datetime(2035, 1, 1, 12, tzinfo=UTC)
