from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event as sqlalchemy_event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import local_day_utc_bounds
from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models import (
    ContextItem,
    Event,
    EventContext,
    Goal,
    GoalTask,
    Reminder,
    ReminderContext,
    Task,
    TaskContext,
    User,
    UserAvailabilityWindow,
    Routine,
    RoutineOccurrence,
)
from app.schemas.planning import DailyPlanningResponse
from app.services import daily_planning as daily_planning_service
from app.services.free_availability import FreeTimeInterval
from app.services.task_allocation import allocate_tasks as real_allocate_tasks
from app.services.task_scheduling import build_task_schedule as real_build_task_schedule
from app.services.daily_planning import DailyPlanningConsistencyError
from app.services import weekly_planning as weekly_planning_service
from app.services.weekly_planning import build_weekly_planning


UTC = timezone.utc


@pytest.fixture
def test_database():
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
    try:
        yield testing_session
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def db(test_database):
    session = test_database()
    session.add(
        User(
            id=1,
            name="Daily Planner",
            email="daily-planner@example.com",
            timezone="UTC",
        )
    )
    session.commit()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(test_database):
    existing_overrides = app.dependency_overrides.copy()

    def override_get_db():
        session = test_database()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(existing_overrides)


def utc(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def add_user(db, *, user_id=2, timezone_name="UTC"):
    user = User(
        id=user_id,
        name=f"User {user_id}",
        email=f"daily-{user_id}@example.com",
        timezone=timezone_name,
    )
    db.add(user)
    db.flush()
    return user


def add_task(
    db,
    *,
    title,
    user_id=1,
    due_at=None,
    duration=None,
    status="pending",
    priority="normal",
):
    task = Task(
        user_id=user_id,
        title=title,
        status=status,
        priority=priority,
        due_at=due_at,
        estimated_duration_minutes=duration,
    )
    db.add(task)
    db.flush()
    return task


def add_goal(db, *, title, target_date=None, user_id=1, status="in_progress"):
    goal = Goal(
        user_id=user_id,
        title=title,
        status=status,
        target_date=target_date,
    )
    db.add(goal)
    db.flush()
    return goal


def add_context(db, *, title, user_id=1, context_type="fact"):
    item = ContextItem(
        user_id=user_id,
        context_type=context_type,
        title=title,
        value=f"{title} value",
        source="manual",
    )
    db.add(item)
    db.flush()
    return item


def fixed_datetime(value):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return value.replace(tzinfo=None)
            return value.astimezone(tz)

    return FrozenDateTime


def test_daily_planning_uses_current_instant_for_today(db, monkeypatch):
    now = utc(2032, 1, 1, 12)
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(now))

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        timezone_name="UTC",
    )

    assert result.plan_date == date(2032, 1, 1)
    assert result.generated_at == now


def test_daily_planning_uses_local_midnight_for_future_date(db, monkeypatch):
    now = utc(2032, 1, 1, 12)
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(now))
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "America/Los_Angeles"

    plan_date = date(2032, 1, 5)
    expected, _ = local_day_utc_bounds(plan_date, ZoneInfo(user.timezone))
    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        plan_date=plan_date,
        timezone_name=user.timezone,
    )

    assert result.plan_date == plan_date
    assert result.generated_at == expected
    assert result.generated_at.utcoffset() == timedelta(0)


def test_daily_planning_uses_local_midnight_for_past_date(db, monkeypatch):
    now = utc(2032, 1, 10, 12)
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(now))
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "America/Los_Angeles"

    plan_date = date(2032, 1, 5)
    expected, _ = local_day_utc_bounds(plan_date, ZoneInfo(user.timezone))
    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        plan_date=plan_date,
        timezone_name=user.timezone,
    )

    assert result.plan_date == plan_date
    assert result.generated_at == expected


def test_daily_planning_resolves_dst_boundaries(db, monkeypatch):
    now = utc(2027, 3, 1, 12)
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(now))
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "America/Los_Angeles"
    plan_date = date(2027, 3, 14)
    start, end = local_day_utc_bounds(plan_date, ZoneInfo(user.timezone))
    event = Event(
        user_id=1,
        title="At DST day start",
        starts_at=start,
        ends_at=None,
    )
    reminder_at_start = Reminder(
        user_id=1,
        title="At DST day start",
        remind_at=start,
        status="pending",
    )
    reminder_at_end = Reminder(
        user_id=1,
        title="At DST day end",
        remind_at=end,
        status="pending",
    )
    availability = UserAvailabilityWindow(
        user_id=1,
        weekday=plan_date.weekday(),
        start_time=time(1),
        end_time=time(4),
    )
    db.add_all([event, reminder_at_start, reminder_at_end, availability])
    db.commit()

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        plan_date=plan_date,
        timezone_name=user.timezone,
    )

    assert result.generated_at == start
    assert end - start == timedelta(hours=23)
    assert result.free_intervals
    assert all(
        start <= interval.starts_at < interval.ends_at <= end
        for interval in result.free_intervals
    )
    assert [item.title for item in result.events] == [event.title]
    assert [item.title for item in result.reminders] == [reminder_at_start.title]


def test_daily_planning_passes_same_evaluation_timestamp(db, monkeypatch):
    now = utc(2032, 1, 1, 12)
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(now))
    captured = {}

    for name in (
        "build_daily_plan",
        "build_task_schedule",
        "build_goal_intelligence",
        "generate_recommendations",
    ):
        original = getattr(daily_planning_service, name)

        def make_spy(service_name, wrapped):
            def spy(*args, **kwargs):
                captured[service_name] = kwargs.get("evaluation_time")
                return wrapped(*args, **kwargs)

            return spy

        monkeypatch.setattr(
            daily_planning_service,
            name,
            make_spy(name, original),
        )

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        timezone_name="UTC",
    )

    assert set(captured.values()) == {result.generated_at}
    assert result.generated_at == now


def test_daily_planning_calculates_free_intervals_once(db, monkeypatch):
    intervals = [
        FreeTimeInterval(
            starts_at=utc(2032, 1, 1, 9),
            ends_at=utc(2032, 1, 1, 12),
        )
    ]
    calls = {"availability": 0, "schedule_interval_is": None, "allocation_interval_is": None}
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(utc(2032, 1, 1, 8)))

    def calculate_once(**kwargs):
        calls["availability"] += 1
        return intervals

    def schedule_spy(*args, **kwargs):
        calls["schedule_interval_is"] = kwargs["free_intervals"] is intervals
        return real_build_task_schedule(*args, **kwargs)

    def allocation_spy(schedule, free_intervals):
        calls["allocation_interval_is"] = free_intervals is intervals
        return real_allocate_tasks(schedule, free_intervals)

    monkeypatch.setattr(daily_planning_service, "calculate_free_intervals", calculate_once)
    monkeypatch.setattr(daily_planning_service, "build_task_schedule", schedule_spy)
    monkeypatch.setattr(daily_planning_service, "allocate_tasks", allocation_spy)

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        timezone_name="UTC",
    )

    assert calls == {
        "availability": 1,
        "schedule_interval_is": True,
        "allocation_interval_is": True,
    }
    assert result.free_intervals[0].starts_at == intervals[0].starts_at


def test_daily_planning_joins_task_outputs_by_id_without_dropping_tasks(db, monkeypatch):
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(utc(2032, 1, 1, 8)))
    task_ready = add_task(db, title="Ready", duration=30)
    task_unknown = add_task(db, title="Unknown", duration=None)
    db.add(
        UserAvailabilityWindow(
            user_id=1,
            weekday=3,
            start_time=time(9),
            end_time=time(10),
        )
    )
    db.commit()

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        timezone_name="UTC",
    )
    planned_ids = {item.id for item in result.tasks}
    scheduling_ids = {item.id for item in result.task_scheduling.tasks}
    allocation_ids = {
        item.id
        for item in (
            result.task_allocation.scheduled_tasks
            + result.task_allocation.unscheduled_tasks
        )
    }

    assert planned_ids == scheduling_ids == allocation_ids == {task_ready.id, task_unknown.id}
    assert len(result.tasks) == len(result.task_scheduling.tasks)
    assert len(result.task_allocation.scheduled_tasks) + len(result.task_allocation.unscheduled_tasks) == len(result.tasks)
    assert [item.task.id for item in result.task_results] == [
        item.id for item in result.tasks
    ]
    assert all(
        item.task.id == item.scheduling.id == item.allocation.id
        for item in result.task_results
    )


def test_daily_planning_rejects_inconsistent_task_ids(db, monkeypatch):
    monkeypatch.setattr(
        daily_planning_service,
        "datetime",
        fixed_datetime(utc(2032, 1, 1, 8)),
    )
    add_task(db, title="Must not be dropped", duration=30)
    db.commit()
    original_scheduler = daily_planning_service.build_task_schedule

    def scheduler_without_task(*args, **kwargs):
        response = original_scheduler(*args, **kwargs)
        return response.model_copy(update={"tasks": []})

    monkeypatch.setattr(
        daily_planning_service,
        "build_task_schedule",
        scheduler_without_task,
    )

    with pytest.raises(DailyPlanningConsistencyError, match="different task IDs"):
        daily_planning_service.build_daily_planning(
            db,
            user_id=1,
            timezone_name="UTC",
        )


def test_daily_planning_rejects_missing_allocation_outcome(db, monkeypatch):
    monkeypatch.setattr(
        daily_planning_service,
        "datetime",
        fixed_datetime(utc(2032, 1, 1, 8)),
    )
    add_task(db, title="Must have allocation outcome", duration=30)
    db.commit()
    original_allocator = daily_planning_service.allocate_tasks

    def allocator_without_outcome(schedule, free_intervals):
        response = original_allocator(schedule, free_intervals)
        return response.model_copy(update={"scheduled_tasks": [], "unscheduled_tasks": []})

    monkeypatch.setattr(
        daily_planning_service,
        "allocate_tasks",
        allocator_without_outcome,
    )

    with pytest.raises(DailyPlanningConsistencyError, match="different task IDs"):
        daily_planning_service.build_daily_planning(
            db,
            user_id=1,
            timezone_name="UTC",
        )


def test_daily_planning_preserves_legacy_overview_fields(db, monkeypatch):
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(utc(2032, 1, 1, 8)))

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        timezone_name="UTC",
    )

    assert isinstance(result, DailyPlanningResponse)
    assert isinstance(result.plan_date, date)
    assert result.timezone == "UTC"
    assert isinstance(result.tasks, list)
    assert isinstance(result.events, list)
    assert isinstance(result.reminders, list)
    assert isinstance(result.observations, list)
    assert result.generated_at.tzinfo is not None
    assert isinstance(result.task_scheduling.tasks, list)
    assert isinstance(result.task_allocation.scheduled_tasks, list)
    assert isinstance(result.goals, list)
    assert isinstance(result.recommendations, list)


def test_daily_planning_includes_existing_planning_components(db, monkeypatch):
    evaluation_time = utc(2032, 1, 1, 8)
    monkeypatch.setattr(
        daily_planning_service,
        "datetime",
        fixed_datetime(evaluation_time),
    )
    overdue_task = add_task(
        db,
        title="Overdue task",
        due_at=evaluation_time - timedelta(hours=1),
    )
    planned_task = add_task(
        db,
        title="Due soon task",
        due_at=evaluation_time + timedelta(hours=2),
        duration=30,
    )
    goal = add_goal(db, title="Near-term goal", target_date=date(2032, 1, 5))
    db.add(GoalTask(goal_id=goal.id, task_id=planned_task.id))
    db.add(
        UserAvailabilityWindow(
            user_id=1,
            weekday=date(2032, 1, 1).weekday(),
            start_time=time(9),
            end_time=time(10),
        )
    )

    task_context = add_context(
        db,
        title="Task constraint",
        context_type="constraint",
    )
    event_context = add_context(
        db,
        title="Event constraint",
        context_type="constraint",
    )
    reminder_context = add_context(db, title="Reminder context")
    event = Event(
        user_id=1,
        title="Upcoming event",
        starts_at=evaluation_time + timedelta(minutes=90),
        ends_at=evaluation_time + timedelta(hours=3),
    )
    reminder = Reminder(
        user_id=1,
        title="Today's reminder",
        remind_at=evaluation_time + timedelta(hours=4),
        status="pending",
    )
    db.add_all([event, reminder])
    db.flush()
    db.add_all(
        [
            TaskContext(task_id=planned_task.id, context_id=task_context.id),
            EventContext(event_id=event.id, context_id=event_context.id),
            ReminderContext(
                reminder_id=reminder.id,
                context_id=reminder_context.id,
            ),
        ]
    )
    db.commit()

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        plan_date=date(2032, 1, 1),
        timezone_name="UTC",
    )

    planned_task_view = next(item for item in result.tasks if item.id == planned_task.id)
    scheduling_view = next(
        item for item in result.task_scheduling.tasks if item.id == planned_task.id
    )
    allocation_view = next(
        item
        for item in result.task_allocation.scheduled_tasks
        if item.id == planned_task.id
    )
    event_view = next(item for item in result.events if item.id == event.id)
    reminder_view = next(item for item in result.reminders if item.id == reminder.id)
    goal_view = next(item for item in result.goals if item.id == goal.id)

    assert planned_task_view.context[0].id == task_context.id
    assert scheduling_view.goal_associations[0].id == goal.id
    assert allocation_view.duration_minutes == 30
    assert event_view.context[0].id == event_context.id
    assert reminder_view.context[0].id == reminder_context.id
    assert any(item.entity_id == overdue_task.id for item in result.observations)
    assert any(item.code == "approaching_target_date" for item in goal_view.insights)
    assert {item.code for item in result.recommendations} >= {
        "overdue_task",
        "task_due_soon",
        "task_constraint",
        "upcoming_event",
    }


def test_daily_planning_handles_empty_results(db, monkeypatch):
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(utc(2032, 1, 1, 8)))

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        timezone_name="UTC",
    )

    assert result.tasks == []
    assert result.events == []
    assert result.reminders == []
    assert result.observations == []
    assert result.free_intervals == []
    assert result.task_scheduling.tasks == []
    assert result.task_allocation.scheduled_tasks == []
    assert result.task_allocation.unscheduled_tasks == []
    assert result.goals == []
    assert result.recommendations == []


def test_daily_planning_isolates_users(db, monkeypatch):
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(utc(2032, 1, 1, 8)))
    add_user(db, user_id=2)
    own_task = add_task(db, title="Owned task")
    other_task = add_task(
        db,
        title="Private task",
        user_id=2,
        due_at=utc(2032, 1, 1, 9),
    )
    db.add(
        Event(
            user_id=2,
            title="Private event",
            starts_at=utc(2032, 1, 1, 9),
            ends_at=utc(2032, 1, 1, 10),
        )
    )
    db.add(
        Reminder(
            user_id=2,
            title="Private reminder",
            remind_at=utc(2032, 1, 1, 9),
        )
    )
    add_goal(db, title="Private goal", user_id=2)
    db.commit()

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        timezone_name="UTC",
    )

    assert [item.id for item in result.tasks] == [own_task.id]
    assert other_task.id not in {item.id for item in result.tasks}
    assert result.events == []
    assert result.reminders == []
    assert result.goals == []
    assert result.recommendations == []


def test_daily_planning_is_read_only(db, monkeypatch):
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(utc(2032, 1, 1, 8)))
    statements = []
    engine = db.get_bind()

    def capture_statement(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}:
            statements.append(statement)

    sqlalchemy_event.listen(engine, "before_cursor_execute", capture_statement)
    try:
        daily_planning_service.build_daily_planning(
            db,
            user_id=1,
            timezone_name="UTC",
        )
    finally:
        sqlalchemy_event.remove(engine, "before_cursor_execute", capture_statement)

    assert statements == []


def register_and_login(client, email, timezone_name="UTC"):
    password = "Correct-Horse-Battery-1"
    registration = client.post(
        "/auth/register",
        json={
            "name": "Daily Planning User",
            "email": email,
            "password": password,
            "timezone": timezone_name,
        },
    )
    assert registration.status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {
        "user": registration.json(),
        "headers": {"Authorization": f"Bearer {login.json()['access_token']}"},
    }


def test_daily_planning_overview_requires_authentication(client):
    response = client.get("/planning/overview")

    assert response.status_code == 401


def test_daily_planning_overview_uses_authenticated_user(client, test_database):
    first = register_and_login(client, "first-daily@example.com")
    second = register_and_login(client, "second-daily@example.com")
    session = test_database()
    try:
        first_task = add_task(session, title="First user's task", user_id=first["user"]["id"])
        second_task = add_task(session, title="Second user's task", user_id=second["user"]["id"])
        session.commit()
        first_task_id = first_task.id
        second_task_id = second_task.id
    finally:
        session.close()

    first_result = client.get("/planning/overview", headers=first["headers"])
    second_result = client.get("/planning/overview", headers=second["headers"])

    assert first_result.status_code == second_result.status_code == 200
    first_payload = first_result.json()
    second_payload = second_result.json()
    assert [task["id"] for task in first_payload["tasks"]] == [first_task_id]
    assert [task["id"] for task in second_payload["tasks"]] == [second_task_id]

    # Keep the canonical per-task result field associated with its task while
    # retaining the legacy overview components consumed by existing clients.
    assert [result["task"]["id"] for result in first_payload["task_results"]] == [
        first_task_id
    ]
    assert [result["task"]["id"] for result in second_payload["task_results"]] == [
        second_task_id
    ]
    for payload in (first_payload, second_payload):
        result = payload["task_results"][0]
        assert result["scheduling"]["id"] == result["task"]["id"]
        assert result["allocation"]["id"] == result["task"]["id"]
        assert "task_scheduling" in payload
        assert "task_allocation" in payload


def test_daily_planning_overview_serializes_empty_task_results(client):
    account = register_and_login(client, "empty-daily-plan@example.com")

    response = client.get(
        "/planning/overview",
        headers=account["headers"],
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["tasks"] == []
    assert payload["task_results"] == []
    assert payload["task_scheduling"]["tasks"] == []
    assert payload["task_allocation"]["scheduled_tasks"] == []
    assert payload["task_allocation"]["unscheduled_tasks"] == []



def test_daily_planning_includes_projected_routines_conflicts_and_read_only_proposals(
    db, monkeypatch
):
    now = utc(2032, 1, 1, 8)
    monkeypatch.setattr(daily_planning_service, "datetime", fixed_datetime(now))
    plan_date = date(2032, 1, 1)
    user = db.query(User).filter(User.id == 1).one()
    db.add_all(
        [
            Routine(
                user_id=1,
                title="Morning exercise",
                recurrence_rule="weekly",
                weekdays=[plan_date.weekday()],
                start_time=time(10),
                end_time=time(11),
                start_date=plan_date,
                timezone="UTC",
                is_active=True,
            ),
            Event(
                user_id=1,
                title="Appointment",
                starts_at=utc(2032, 1, 1, 10, 30),
                ends_at=utc(2032, 1, 1, 11, 30),
            ),
            UserAvailabilityWindow(
                user_id=1,
                weekday=plan_date.weekday(),
                start_time=time(9),
                end_time=time(17),
            ),
        ]
    )
    db.commit()

    result = daily_planning_service.build_daily_planning(
        db,
        user_id=1,
        plan_date=plan_date,
        timezone_name=user.timezone,
    )

    assert len(result.routine_occurrences) == 1
    occurrence = result.routine_occurrences[0]
    assert occurrence.title == "Morning exercise"
    assert occurrence.persisted is False
    assert occurrence.starts_at == utc(2032, 1, 1, 10)

    assert any(
        conflict.conflict_type == "event_routine_overlap"
        for conflict in result.conflicts
    )
    proposal = next(
        item
        for item in result.reschedule_proposals
        if item.target_type == "routine_occurrence"
    )
    assert proposal.entity_id is None
    assert proposal.routine_id == occurrence.routine_id
    assert proposal.local_date == plan_date
    assert proposal.proposed_starts_at == utc(2032, 1, 1, 9)
    assert proposal.proposed_ends_at == utc(2032, 1, 1, 10)

    # Planning and proposals are read-only: projection does not persist rows.
    assert db.query(RoutineOccurrence).count() == 0



def test_weekly_planning_allocates_each_task_at_most_once_across_seven_days(db):
    week_start = date(2032, 1, 5)  # Monday
    for offset in range(7):
        db.add(
            UserAvailabilityWindow(
                user_id=1,
                weekday=(week_start + timedelta(days=offset)).weekday(),
                start_time=time(9),
                end_time=time(11),
            )
        )
    first = add_task(db, title="First task", duration=90)
    second = add_task(db, title="Second task", duration=90)
    db.commit()

    result = build_weekly_planning(
        db,
        user_id=1,
        start_date=week_start,
        timezone_name="UTC",
    )

    scheduled = [
        allocation
        for day in result.days
        for allocation in day.scheduled_tasks
    ]
    scheduled_ids = [allocation.id for allocation in scheduled]

    assert len(result.days) == 7
    assert result.start_date == week_start
    assert result.end_date == week_start + timedelta(days=6)
    assert sorted(scheduled_ids) == sorted([first.id, second.id])
    assert len(scheduled_ids) == len(set(scheduled_ids))
    assert result.total_scheduled_task_minutes == 180
    assert result.total_free_minutes == 840
    assert result.unscheduled_tasks == []



def test_weekly_planning_endpoint_requires_authentication_and_returns_seven_days(client):
    unauthorized = client.get("/planning/week")
    assert unauthorized.status_code == 401

    account = register_and_login(client, "weekly-plan@example.com")
    response = client.get(
        "/planning/week",
        headers=account["headers"],
        params={"start_date": "2032-01-05"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["start_date"] == "2032-01-05"
    assert payload["end_date"] == "2032-01-11"
    assert len(payload["days"]) == 7
    assert payload["total_free_minutes"] == 0
    assert payload["days"][0]["plan_date"] == "2032-01-05"



def test_current_week_allocation_never_uses_elapsed_time_and_clips_today(
    db, monkeypatch
):
    week_start = date(2032, 1, 5)  # Monday
    now = utc(2032, 1, 7, 10)  # Wednesday
    monkeypatch.setattr(
        weekly_planning_service,
        "datetime",
        fixed_datetime(now),
    )
    for offset in range(7):
        db.add(
            UserAvailabilityWindow(
                user_id=1,
                weekday=(week_start + timedelta(days=offset)).weekday(),
                start_time=time(9),
                end_time=time(11),
            )
        )
    add_task(db, title="First task", duration=90)
    add_task(db, title="Second task", duration=90)
    db.commit()

    result = build_weekly_planning(
        db,
        user_id=1,
        start_date=week_start,
        timezone_name="UTC",
    )

    assert result.total_free_minutes == 540
    scheduled = [
        item
        for day in result.days
        for item in day.scheduled_tasks
    ]
    assert len(scheduled) == 2
    assert all(item.starts_at >= utc(2032, 1, 8, 9) for item in scheduled)
    assert result.days[0].free_intervals == []
    assert result.days[1].free_intervals == []
    assert result.days[2].free_intervals[0].starts_at == now
