from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, event as sqlalchemy_event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import (
    ContextItem,
    Event,
    EventContext,
    Reminder,
    ReminderContext,
    Task,
    TaskContext,
    User,
)
from app.services.planning import build_daily_plan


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
    session.add(
        User(
            id=1,
            name="Planning User",
            email="planning@example.com",
            timezone="UTC",
        )
    )
    session.commit()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def add_user(db, *, user_id: int, email: str, timezone_name: str = "UTC"):
    user = User(
        id=user_id,
        name=f"User {user_id}",
        email=email,
        timezone=timezone_name,
    )
    db.add(user)
    db.flush()
    return user


def add_task(
    db,
    *,
    title: str,
    user_id: int = 1,
    status: str = "pending",
    due_at: datetime | None = None,
):
    task = Task(
        user_id=user_id,
        title=title,
        status=status,
        due_at=due_at,
    )
    db.add(task)
    db.flush()
    return task


def add_event(
    db,
    *,
    title: str,
    starts_at: datetime,
    ends_at: datetime | None,
    user_id: int = 1,
):
    event = Event(
        user_id=user_id,
        title=title,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    db.add(event)
    db.flush()
    return event


def add_reminder(
    db,
    *,
    title: str,
    remind_at: datetime,
    status: str = "pending",
    user_id: int = 1,
):
    reminder = Reminder(
        user_id=user_id,
        title=title,
        remind_at=remind_at,
        status=status,
    )
    db.add(reminder)
    db.flush()
    return reminder


def add_context(db, *, title: str, user_id: int = 1):
    context = ContextItem(
        user_id=user_id,
        context_type="fact",
        title=title,
        value=f"{title} value",
    )
    db.add(context)
    db.flush()
    return context


def as_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


def test_user_local_boundaries_include_overlapping_and_point_events(db):
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "America/Los_Angeles"

    plan_date = date(2027, 3, 14)
    local_timezone = ZoneInfo(user.timezone)
    local_start = datetime.combine(plan_date, time.min, tzinfo=local_timezone)
    local_end = datetime.combine(
        plan_date + timedelta(days=1),
        time.min,
        tzinfo=local_timezone,
    )
    assert local_end.astimezone(timezone.utc) - local_start.astimezone(timezone.utc) == timedelta(hours=23)

    crossing_into_day = add_event(
        db,
        title="Crosses into local day",
        starts_at=as_utc(local_start - timedelta(minutes=30)),
        ends_at=as_utc(local_start + timedelta(minutes=30)),
    )
    crossing_out_of_day = add_event(
        db,
        title="Crosses out of local day",
        starts_at=as_utc(local_end - timedelta(minutes=30)),
        ends_at=as_utc(local_end + timedelta(minutes=30)),
    )
    point_at_start = add_event(
        db,
        title="Point at local start",
        starts_at=as_utc(local_start),
        ends_at=None,
    )
    point_before_start = add_event(
        db,
        title="Point before local start",
        starts_at=as_utc(local_start - timedelta(minutes=1)),
        ends_at=None,
    )
    ended_at_start = add_event(
        db,
        title="Ends at local start",
        starts_at=as_utc(local_start - timedelta(hours=1)),
        ends_at=as_utc(local_start),
    )
    point_at_end = add_event(
        db,
        title="Point at local end",
        starts_at=as_utc(local_end),
        ends_at=None,
    )

    result = build_daily_plan(db, user_id=1, plan_date=plan_date)

    assert result.plan_date == plan_date
    assert result.timezone == "America/Los_Angeles"
    assert {event.id for event in result.events} == {
        crossing_into_day.id,
        crossing_out_of_day.id,
        point_at_start.id,
    }
    assert point_before_start.id not in {event.id for event in result.events}
    assert ended_at_start.id not in {event.id for event in result.events}
    assert point_at_end.id not in {event.id for event in result.events}


def test_only_pending_reminders_within_local_day_are_included(db):
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "America/New_York"
    plan_date = date(2030, 7, 7)
    local_timezone = ZoneInfo(user.timezone)
    local_start = datetime.combine(plan_date, time.min, tzinfo=local_timezone)
    local_end = datetime.combine(
        plan_date + timedelta(days=1),
        time.min,
        tzinfo=local_timezone,
    )

    pending = add_reminder(
        db,
        title="Pending reminder",
        remind_at=as_utc(local_start + timedelta(hours=1)),
    )
    cancelled = add_reminder(
        db,
        title="Cancelled reminder",
        remind_at=as_utc(local_start + timedelta(hours=2)),
        status="cancelled",
    )
    triggered = add_reminder(
        db,
        title="Triggered reminder",
        remind_at=as_utc(local_start + timedelta(hours=3)),
        status="triggered",
    )
    outside_day = add_reminder(
        db,
        title="Next local day",
        remind_at=as_utc(local_end),
    )

    result = build_daily_plan(db, user_id=1, plan_date=plan_date)

    assert [reminder.id for reminder in result.reminders] == [pending.id]
    assert cancelled.id not in {reminder.id for reminder in result.reminders}
    assert triggered.id not in {reminder.id for reminder in result.reminders}
    assert outside_day.id not in {reminder.id for reminder in result.reminders}


def test_unfinished_tasks_without_deadlines_are_included_and_overdue_is_observed(db):
    now = datetime.now(timezone.utc)
    overdue = add_task(
        db,
        title="Overdue task",
        due_at=now - timedelta(hours=1),
    )
    no_deadline = add_task(db, title="No deadline")
    in_progress_no_deadline = add_task(
        db,
        title="In progress without deadline",
        status="in_progress",
    )
    completed = add_task(
        db,
        title="Completed task",
        status="completed",
        due_at=now - timedelta(days=1),
    )
    cancelled = add_task(
        db,
        title="Cancelled task",
        status="cancelled",
        due_at=now - timedelta(days=1),
    )

    result = build_daily_plan(db, user_id=1, plan_date=now.date())

    task_ids = {task.id for task in result.tasks}
    assert task_ids == {overdue.id, no_deadline.id, in_progress_no_deadline.id}
    assert next(task for task in result.tasks if task.id == no_deadline.id).due_at is None
    assert [observation.entity_id for observation in result.observations] == [overdue.id]
    assert completed.id not in task_ids
    assert cancelled.id not in task_ids


def test_build_daily_plan_uses_supplied_evaluation_time_for_overdue_observations(db):
    evaluation_time = datetime(
        2032,
        1,
        1,
        10,
        tzinfo=timezone(timedelta(hours=2)),
    )
    evaluation_time_utc = datetime(2032, 1, 1, 8, tzinfo=timezone.utc)
    overdue = add_task(
        db,
        title="Before evaluation time",
        due_at=evaluation_time_utc - timedelta(microseconds=1),
    )
    not_overdue = add_task(
        db,
        title="After evaluation time",
        due_at=evaluation_time_utc + timedelta(microseconds=1),
    )

    result = build_daily_plan(
        db,
        user_id=1,
        plan_date=date(2032, 1, 1),
        evaluation_time=evaluation_time,
    )

    assert [observation.entity_id for observation in result.observations] == [overdue.id]
    assert not_overdue.id not in {item.entity_id for item in result.observations}


def test_empty_planning_data_returns_empty_collections(db):
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "Pacific/Auckland"

    result = build_daily_plan(db, user_id=1, plan_date=date(2031, 5, 6))

    assert result.plan_date == date(2031, 5, 6)
    assert result.timezone == "Pacific/Auckland"
    assert result.tasks == []
    assert result.events == []
    assert result.reminders == []
    assert result.observations == []


def test_planning_isolates_users_and_their_context(db):
    add_user(db, user_id=2, email="other@example.com")
    own_task = add_task(db, title="Own task")
    other_task = add_task(db, title="Other task", user_id=2)
    own_event = add_event(
        db,
        title="Own event",
        starts_at=datetime(2032, 1, 1, 10, tzinfo=timezone.utc),
        ends_at=datetime(2032, 1, 1, 11, tzinfo=timezone.utc),
    )
    other_event = add_event(
        db,
        title="Other event",
        starts_at=datetime(2032, 1, 1, 12, tzinfo=timezone.utc),
        ends_at=datetime(2032, 1, 1, 13, tzinfo=timezone.utc),
        user_id=2,
    )
    own_reminder = add_reminder(
        db,
        title="Own reminder",
        remind_at=datetime(2032, 1, 1, 14, tzinfo=timezone.utc),
    )
    other_reminder = add_reminder(
        db,
        title="Other reminder",
        remind_at=datetime(2032, 1, 1, 15, tzinfo=timezone.utc),
        user_id=2,
    )
    own_context = add_context(db, title="Own context")
    other_context = add_context(db, title="Other context", user_id=2)
    db.add_all(
        [
            TaskContext(task_id=own_task.id, context_id=own_context.id),
            TaskContext(task_id=own_task.id, context_id=other_context.id),
            TaskContext(task_id=other_task.id, context_id=other_context.id),
            EventContext(event_id=own_event.id, context_id=own_context.id),
            EventContext(event_id=own_event.id, context_id=other_context.id),
            EventContext(event_id=other_event.id, context_id=other_context.id),
            ReminderContext(
                reminder_id=own_reminder.id,
                context_id=own_context.id,
            ),
            ReminderContext(
                reminder_id=own_reminder.id,
                context_id=other_context.id,
            ),
            ReminderContext(
                reminder_id=other_reminder.id,
                context_id=other_context.id,
            ),
        ]
    )
    db.commit()

    result = build_daily_plan(db, user_id=1, plan_date=date(2032, 1, 1))

    assert [task.id for task in result.tasks] == [own_task.id]
    assert [event.id for event in result.events] == [own_event.id]
    assert [reminder.id for reminder in result.reminders] == [own_reminder.id]
    assert result.tasks[0].context[0].id == own_context.id
    assert result.events[0].context[0].id == own_context.id
    assert result.reminders[0].context[0].id == own_context.id


def test_invalid_user_timezone_is_rejected_by_planning(db):
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "Invalid/Timezone"
    db.commit()

    with pytest.raises(ValueError, match="timezone is invalid"):
        build_daily_plan(db, user_id=1, plan_date=date(2031, 1, 1))


def _count_context_queries(db, action) -> int:
    statements: list[str] = []
    context_tables = (
        "task_contexts",
        "event_contexts",
        "reminder_contexts",
    )

    def count_context_statement(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        normalized = statement.lower()
        if any(table in normalized for table in context_tables):
            statements.append(normalized)

    engine = db.get_bind()
    sqlalchemy_event.listen(engine, "before_cursor_execute", count_context_statement)
    try:
        action()
    finally:
        sqlalchemy_event.remove(
            engine,
            "before_cursor_execute",
            count_context_statement,
        )

    return len(statements)


def _add_planning_context_records(db, count: int, plan_date: date) -> None:
    day_start = datetime.combine(plan_date, time.min, tzinfo=timezone.utc)
    for index in range(count):
        task = add_task(db, title=f"Task {index}")
        event = add_event(
            db,
            title=f"Event {index}",
            starts_at=day_start + timedelta(hours=10, minutes=index),
            ends_at=day_start + timedelta(hours=11, minutes=index),
        )
        reminder = add_reminder(
            db,
            title=f"Reminder {index}",
            remind_at=day_start + timedelta(hours=12, minutes=index),
        )
        contexts = [
            add_context(db, title=f"Task context {index}"),
            add_context(db, title=f"Event context {index}"),
            add_context(db, title=f"Reminder context {index}"),
        ]
        db.add_all(
            [
                TaskContext(task_id=task.id, context_id=contexts[0].id),
                EventContext(event_id=event.id, context_id=contexts[1].id),
                ReminderContext(
                    reminder_id=reminder.id,
                    context_id=contexts[2].id,
                ),
            ]
        )
    db.commit()


def test_planning_context_query_count_is_bounded_as_collections_grow(db):
    plan_date = date(2035, 4, 5)
    _add_planning_context_records(db, 1, plan_date)

    one_entity_query_count = _count_context_queries(
        db,
        lambda: build_daily_plan(db, user_id=1, plan_date=plan_date),
    )

    _add_planning_context_records(db, 7, plan_date)
    many_entity_query_count = _count_context_queries(
        db,
        lambda: build_daily_plan(db, user_id=1, plan_date=plan_date),
    )

    assert one_entity_query_count == 3
    assert many_entity_query_count == one_entity_query_count
