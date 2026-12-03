from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, event as sqlalchemy_event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Goal, GoalTask, Task, TaskDependency, User, UserAvailabilityWindow
from app.services.free_availability import FreeTimeInterval
from app.services.task_scheduling import (
    DUE_SOON_HOURS,
    GOAL_NEARING_DAYS,
    build_task_schedule,
)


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
    session.add(User(id=1, name="Schedule User", email="schedule@example.com", timezone="UTC"))
    session.flush()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def add_user(db, *, user_id=2, timezone_name="UTC"):
    user = User(
        id=user_id,
        name=f"User {user_id}",
        email=f"schedule-{user_id}@example.com",
        timezone=timezone_name,
    )
    db.add(user)
    db.flush()
    return user


def add_task(
    db,
    *,
    task_id,
    title=None,
    user_id=1,
    status="pending",
    priority="normal",
    due_at=None,
    duration=None,
):
    task = Task(
        id=task_id,
        user_id=user_id,
        title=title or f"Task {task_id}",
        status=status,
        priority=priority,
        due_at=due_at,
        estimated_duration_minutes=duration,
    )
    db.add(task)
    db.flush()
    return task


def add_dependency(db, *, task_id, prerequisite_id, user_id=1):
    db.add(TaskDependency(
        user_id=user_id,
        task_id=task_id,
        depends_on_task_id=prerequisite_id,
    ))


def add_window(db, *, weekday, start, end, user_id=1):
    db.add(UserAvailabilityWindow(
        user_id=user_id,
        weekday=weekday,
        start_time=start,
        end_time=end,
    ))


def add_goal(db, *, goal_id, user_id=1, status="in_progress", target_date=None):
    goal = Goal(
        id=goal_id,
        user_id=user_id,
        title=f"Goal {goal_id}",
        status=status,
        target_date=target_date,
    )
    db.add(goal)
    db.flush()
    return goal


def ids(response):
    return [item.id for item in response.tasks]


def test_completed_and_cancelled_tasks_are_excluded(db):
    add_task(db, task_id=1, status="completed")
    add_task(db, task_id=2, status="cancelled")
    add_task(db, task_id=3, status="in_progress")
    db.commit()

    response = build_task_schedule(db, user_id=1, schedule_date=date(2026, 6, 1))

    assert ids(response) == [3]


def test_pending_prerequisite_blocks_task(db):
    add_task(db, task_id=1)
    add_task(db, task_id=2, status="pending")
    add_dependency(db, task_id=1, prerequisite_id=2)
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.blocked is True
    assert result.scheduling_status == "blocked"
    assert [item.id for item in result.unmet_prerequisites] == [2]


def test_completed_prerequisite_satisfies_dependency(db):
    add_task(db, task_id=1, duration=30)
    add_task(db, task_id=2, status="completed")
    add_dependency(db, task_id=1, prerequisite_id=2)
    add_window(db, weekday=0, start=time(9), end=time(12))
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.blocked is False
    assert result.unmet_prerequisites == []
    assert result.scheduling_status == "ready"


def test_cancelled_prerequisite_remains_blocking(db):
    add_task(db, task_id=1)
    add_task(db, task_id=2, status="cancelled")
    add_dependency(db, task_id=1, prerequisite_id=2)
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.blocked is True
    assert result.unmet_prerequisites[0].status == "cancelled"


def test_direct_and_multiple_unmet_prerequisites(db):
    add_task(db, task_id=1)
    add_task(db, task_id=2)
    add_task(db, task_id=3)
    add_dependency(db, task_id=1, prerequisite_id=2)
    add_dependency(db, task_id=1, prerequisite_id=3)
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert [item.id for item in result.unmet_prerequisites] == [2, 3]


def test_urgency_bands_rank_in_order(db):
    now = datetime.now(timezone.utc)
    add_task(db, task_id=1, title="No deadline")
    add_task(db, task_id=2, title="Later", due_at=now + timedelta(days=10))
    add_task(db, task_id=3, title="Due soon", due_at=now + timedelta(hours=DUE_SOON_HOURS - 1))
    add_task(db, task_id=4, title="Overdue", due_at=now - timedelta(minutes=1))

    goal = add_goal(
        db,
        goal_id=10,
        target_date=(now.date() + timedelta(days=GOAL_NEARING_DAYS)),
    )
    add_task(db, task_id=5, title="Goal task")
    db.add(GoalTask(goal_id=goal.id, task_id=5))
    db.commit()

    response = build_task_schedule(db, 1, now.date())

    assert ids(response)[:4] == [4, 3, 5, 2]


def test_priority_and_stable_id_tie_breaking(db):
    add_task(db, task_id=1, title="Normal", priority="normal")
    add_task(db, task_id=2, title="Low", priority="low")
    add_task(db, task_id=3, title="High", priority="high")
    add_task(db, task_id=4, title="High first ID", priority="high")
    db.commit()

    response = build_task_schedule(db, 1, date(2026, 6, 1))

    assert ids(response) == [3, 4, 1, 2]


def test_known_duration_fits_contiguous_interval(db):
    add_task(db, task_id=1, duration=60)
    add_window(db, weekday=0, start=time(9), end=time(12))
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.fits_available_time is True
    assert result.suggested_starts_at == datetime(2026, 6, 1, 9, tzinfo=timezone.utc)
    assert result.suggested_ends_at == datetime(2026, 6, 1, 10, tzinfo=timezone.utc)


def test_precomputed_intervals_skip_availability_recalculation_and_normalize_time(
    db,
    monkeypatch,
):
    task = add_task(
        db,
        task_id=1,
        duration=30,
        due_at=datetime(2031, 5, 6, 8, tzinfo=timezone.utc),
    )
    db.commit()
    reference = datetime(
        2031,
        5,
        6,
        10,
        tzinfo=timezone(timedelta(hours=2)),
    )
    supplied_intervals = [
        FreeTimeInterval(
            starts_at=datetime(2031, 5, 6, 9, tzinfo=timezone.utc),
            ends_at=datetime(2031, 5, 6, 10, tzinfo=timezone.utc),
        )
    ]

    def fail_if_calculated(*args, **kwargs):
        raise AssertionError("precomputed intervals should be used")

    monkeypatch.setattr(
        "app.services.task_scheduling.calculate_free_intervals",
        fail_if_calculated,
    )

    response = build_task_schedule(
        db,
        user_id=1,
        schedule_date=date(2031, 5, 6),
        free_intervals=supplied_intervals,
        evaluation_time=reference,
    )

    assert response.generated_at == datetime(2031, 5, 6, 8, tzinfo=timezone.utc)
    assert response.tasks[0].id == task.id
    assert response.tasks[0].urgency_category == "due_soon"
    assert response.tasks[0].suggested_starts_at == supplied_intervals[0].starts_at


def test_known_duration_not_fitting_any_interval(db):
    add_task(db, task_id=1, duration=180)
    add_window(db, weekday=0, start=time(9), end=time(11))
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.fits_available_time is False
    assert result.scheduling_status == "no_contiguous_interval"


def test_unknown_duration(db):
    add_task(db, task_id=1, duration=None)
    add_window(db, weekday=0, start=time(9), end=time(12))
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.estimated_duration_minutes is None
    assert result.fits_available_time is None
    assert result.scheduling_status == "duration_unknown"


def test_separate_intervals_cannot_be_combined(db):
    add_task(db, task_id=1, duration=180)
    add_window(db, weekday=0, start=time(9), end=time(10, 30))
    add_window(db, weekday=0, start=time(11), end=time(12, 30))
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.scheduling_status == "no_contiguous_interval"


def test_empty_availability(db):
    add_task(db, task_id=1, duration=30)
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.fits_available_time is False


def test_active_and_inactive_goal_associations(db):
    active = add_goal(db, goal_id=10, status="in_progress", target_date=date(2026, 6, 3))
    inactive = add_goal(db, goal_id=11, status="completed", target_date=date(2026, 6, 2))
    task = add_task(db, task_id=1)
    db.add(GoalTask(goal_id=active.id, task_id=task.id))
    db.add(GoalTask(goal_id=inactive.id, task_id=task.id))
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert [goal.id for goal in result.goal_associations] == [10, 11]


def test_cross_user_isolation(db):
    add_user(db, user_id=2)
    add_task(db, task_id=1, user_id=1, title="Owned")
    add_task(db, task_id=2, user_id=2, title="Other")
    goal = add_goal(db, goal_id=20, user_id=2)
    db.add(GoalTask(goal_id=goal.id, task_id=2))
    add_window(db, weekday=0, start=time(9), end=time(10), user_id=2)
    db.commit()

    response = build_task_schedule(db, 1, date(2026, 6, 1))

    assert ids(response) == [1]


def test_tasks_without_dependencies(db):
    add_task(db, task_id=1, duration=30)
    add_window(db, weekday=0, start=time(9), end=time(12))
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert result.blocked is False
    assert result.unmet_prerequisites == []


def test_empty_task_collection(db):
    db.commit()

    response = build_task_schedule(db, 1, date(2026, 6, 1))

    assert response.tasks == []


def test_today_urgency_uses_actual_instant_and_due_soon_boundary(db, monkeypatch):
    import app.services.task_scheduling as scheduling_service

    frozen_now = datetime(2031, 5, 6, 19, tzinfo=timezone.utc)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return frozen_now.replace(tzinfo=None)
            return frozen_now.astimezone(tz)

    monkeypatch.setattr(scheduling_service, "datetime", FrozenDateTime)

    add_task(db, task_id=1, due_at=frozen_now - timedelta(microseconds=1))
    add_task(db, task_id=2, due_at=frozen_now + timedelta(hours=24))
    add_task(db, task_id=3, due_at=frozen_now + timedelta(hours=24, microseconds=1))
    db.commit()

    response = build_task_schedule(db, 1, date(2031, 5, 6))

    categories = {item.id: item.urgency_category for item in response.tasks}
    assert categories[1] == "overdue"
    assert categories[2] == "due_soon"
    assert categories[3] == "later_deadline"


def test_future_schedule_date_uses_local_midnight_and_due_soon_window(db, monkeypatch):
    import app.services.task_scheduling as scheduling_service

    frozen_now = datetime(2031, 5, 6, 19, tzinfo=timezone.utc)
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "America/Los_Angeles"

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return frozen_now.replace(tzinfo=None)
            return frozen_now.astimezone(tz)

    monkeypatch.setattr(scheduling_service, "datetime", FrozenDateTime)

    schedule_date = date(2031, 5, 10)
    schedule_midnight = datetime(
        2031,
        5,
        10,
        tzinfo=ZoneInfo("America/Los_Angeles"),
    ).astimezone(timezone.utc)

    add_task(db, task_id=1, due_at=schedule_midnight - timedelta(microseconds=1))
    add_task(db, task_id=2, due_at=schedule_midnight + timedelta(hours=24))
    add_task(db, task_id=3, due_at=schedule_midnight + timedelta(hours=24, microseconds=1))
    db.commit()

    response = build_task_schedule(db, 1, schedule_date)

    categories = {item.id: item.urgency_category for item in response.tasks}
    assert categories[1] == "overdue"
    assert categories[2] == "due_soon"
    assert categories[3] == "later_deadline"


def test_future_schedule_goal_nearing_is_relative_to_requested_date(db):
    add_task(db, task_id=1)
    add_task(db, task_id=2)
    add_goal(db, goal_id=10, target_date=date(2031, 5, 17))
    add_goal(db, goal_id=11, target_date=date(2031, 5, 18))
    db.add(GoalTask(goal_id=10, task_id=1))
    db.add(GoalTask(goal_id=11, task_id=2))
    db.commit()

    response = build_task_schedule(db, 1, date(2031, 5, 10))

    categories = {item.id: item.urgency_category for item in response.tasks}
    assert categories[1] == "goal_nearing"
    assert categories[2] == "no_deadline"


def test_ready_reason_explains_individual_fit_is_not_a_reservation(db):
    add_task(db, task_id=1, duration=30)
    add_window(db, weekday=0, start=time(9), end=time(12))
    db.commit()

    result = build_task_schedule(db, 1, date(2026, 6, 1)).tasks[0]

    assert "not reserved" in result.reason
    assert "may overlap" in result.reason
