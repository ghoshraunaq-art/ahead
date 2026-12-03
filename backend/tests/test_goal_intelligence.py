from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event as sqlalchemy_event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models import (
    ContextItem,
    Goal,
    GoalContext,
    GoalTask,
    Resource,
    ResourceContext,
    Task,
    User,
)
from app.services import goal_intelligence as goal_intelligence_service
from app.services.goal_intelligence import build_goal_intelligence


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
            name="Goal User",
            email="goal-user@example.com",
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


def add_user(
    db,
    *,
    user_id: int,
    email: str,
    timezone_name: str = "UTC",
) -> User:
    user = User(
        id=user_id,
        name=f"User {user_id}",
        email=email,
        timezone=timezone_name,
    )
    db.add(user)
    db.flush()
    return user


def add_goal(
    db,
    *,
    title: str,
    user_id: int = 1,
    status: str = "in_progress",
    progress: int = 0,
    target_date: date | None = None,
) -> Goal:
    goal = Goal(
        user_id=user_id,
        title=title,
        status=status,
        progress=progress,
        target_date=target_date,
    )
    db.add(goal)
    db.flush()
    return goal


def add_user(db, *, user_id: int, email: str, timezone_name: str = "UTC") -> User:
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
) -> Task:
    task = Task(
        user_id=user_id,
        title=title,
        status=status,
        due_at=due_at,
    )
    db.add(task)
    db.flush()
    return task


def add_context(
    db,
    *,
    title: str,
    user_id: int = 1,
    created_at: datetime | None = None,
) -> ContextItem:
    values = {}
    if created_at is not None:
        values["created_at"] = created_at
        values["updated_at"] = created_at
    context = ContextItem(
        user_id=user_id,
        context_type="fact",
        title=title,
        value=f"{title} value",
        **values,
    )
    db.add(context)
    db.flush()
    return context


def add_resource(
    db,
    *,
    title: str,
    user_id: int = 1,
    content: str | None = None,
) -> Resource:
    resource = Resource(
        user_id=user_id,
        title=title,
        resource_type="note",
        content=content,
    )
    db.add(resource)
    db.flush()
    return resource


def link_goal_task(db, goal: Goal, task: Task) -> None:
    db.add(GoalTask(goal_id=goal.id, task_id=task.id))


def link_goal_context(db, goal: Goal, context: ContextItem) -> None:
    db.add(GoalContext(goal_id=goal.id, context_id=context.id))


def link_resource_context(db, resource: Resource, context: ContextItem) -> None:
    db.add(ResourceContext(resource_id=resource.id, context_id=context.id))


def register_and_login(client: TestClient, email: str):
    registration = client.post(
        "/auth/register",
        json={
            "name": "Goal API User",
            "email": email,
            "password": "Correct-Horse-Battery-1",
            "timezone": "UTC",
        },
    )
    assert registration.status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": email, "password": "Correct-Horse-Battery-1"},
    )
    assert login.status_code == 200
    return {
        "user": registration.json(),
        "headers": {
            "Authorization": f"Bearer {login.json()['access_token']}"
        },
    }


def test_goal_task_metrics_and_progress_are_user_managed(db):
    timezone_name = "America/Los_Angeles"
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = timezone_name
    local_now = datetime.now(ZoneInfo(timezone_name))
    goal = add_goal(
        db,
        title="Improve fitness",
        status="in_progress",
        progress=43,
    )

    task_cases = [
        ("Completed overdue", "completed", local_now - timedelta(days=1)),
        ("Cancelled overdue", "cancelled", local_now - timedelta(days=1)),
        ("Overdue active", "pending", local_now - timedelta(hours=2)),
        ("Upcoming pending", "pending", local_now + timedelta(days=2)),
        ("Upcoming in progress", "in_progress", local_now + timedelta(days=6)),
        ("Far future", "pending", local_now + timedelta(days=8)),
        ("No deadline", "pending", None),
    ]
    for title, status, due_local in task_cases:
        task = add_task(
            db,
            title=title,
            status=status,
            due_at=due_local.astimezone(timezone.utc) if due_local else None,
        )
        link_goal_task(db, goal, task)
    db.commit()

    result = build_goal_intelligence(db, user_id=1)
    summary = result.goals[0]

    assert summary.progress == 43
    assert summary.task_metrics.total == 7
    assert summary.task_metrics.completed == 1
    assert summary.task_metrics.active == 5
    assert summary.task_metrics.overdue == 1
    assert summary.task_metrics.upcoming == 2
    assert {insight.code for insight in summary.insights} == {
        "overdue_contributing_work",
        "upcoming_contributing_work",
    }
    db.refresh(goal)
    assert goal.progress == 43


def test_task_upcoming_window_includes_exact_seven_day_cutoff(
    db,
    monkeypatch,
):
    frozen_now = datetime(2031, 5, 6, 12, tzinfo=timezone.utc)
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "America/Los_Angeles"
    local_now = frozen_now.astimezone(ZoneInfo(user.timezone))
    cutoff = local_now + timedelta(days=7)
    goal = add_goal(db, title="Boundary goal")
    at_cutoff = add_task(
        db,
        title="At cutoff",
        due_at=cutoff.astimezone(timezone.utc),
    )
    beyond_cutoff = add_task(
        db,
        title="Beyond cutoff",
        due_at=(cutoff + timedelta(microseconds=1)).astimezone(timezone.utc),
    )
    link_goal_task(db, goal, at_cutoff)
    link_goal_task(db, goal, beyond_cutoff)
    db.commit()

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return frozen_now.replace(tzinfo=None)
            return frozen_now.astimezone(tz)

    monkeypatch.setattr(goal_intelligence_service, "datetime", FrozenDateTime)

    summary = build_goal_intelligence(db, user_id=1).goals[0]

    assert summary.task_metrics.upcoming == 1
    assert any(
        insight.code == "upcoming_contributing_work"
        for insight in summary.insights
    )


def test_goal_target_date_rules_use_local_calendar_days(db):
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "Pacific/Kiritimati"
    local_today = datetime.now(ZoneInfo(user.timezone)).date()

    overdue_goal = add_goal(
        db,
        title="Past target",
        target_date=local_today - timedelta(days=1),
    )
    approaching_goal = add_goal(
        db,
        title="Target in seven days",
        target_date=local_today + timedelta(days=7),
    )
    outside_window = add_goal(
        db,
        title="Target in eight days",
        target_date=local_today + timedelta(days=8),
    )
    db.commit()

    result = build_goal_intelligence(db, user_id=1)
    insights_by_goal = {goal.id: {item.code for item in goal.insights} for goal in result.goals}

    assert "overdue_goal" in insights_by_goal[overdue_goal.id]
    assert "approaching_target_date" in insights_by_goal[approaching_goal.id]
    assert "approaching_target_date" not in insights_by_goal[outside_window.id]
    assert "overdue_goal" not in insights_by_goal[outside_window.id]
    assert result.timezone == "Pacific/Kiritimati"


def test_goal_intelligence_uses_supplied_reference_time_for_local_insights(db):
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "America/Los_Angeles"
    reference = datetime(
        2031,
        5,
        6,
        14,
        tzinfo=timezone(timedelta(hours=2)),
    )
    reference_utc = datetime(2031, 5, 6, 12, tzinfo=timezone.utc)

    overdue_goal = add_goal(
        db,
        title="Past target",
        target_date=date(2031, 5, 5),
    )
    approaching_goal = add_goal(
        db,
        title="Target within seven days",
        target_date=date(2031, 5, 13),
    )
    outside_goal = add_goal(
        db,
        title="Target outside window",
        target_date=date(2031, 5, 14),
    )
    overdue_task = add_task(
        db,
        title="Overdue linked task",
        due_at=reference_utc - timedelta(minutes=1),
    )
    upcoming_task = add_task(
        db,
        title="Task at seven-day cutoff",
        due_at=reference_utc + timedelta(days=7),
    )
    link_goal_task(db, approaching_goal, overdue_task)
    link_goal_task(db, approaching_goal, upcoming_task)
    db.commit()

    result = build_goal_intelligence(db, user_id=1, evaluation_time=reference)
    summaries = {goal.id: goal for goal in result.goals}

    assert result.generated_at == reference_utc
    assert result.generated_at.utcoffset() == timedelta(0)
    assert {insight.code for insight in summaries[overdue_goal.id].insights} >= {
        "overdue_goal",
    }
    assert {insight.code for insight in summaries[approaching_goal.id].insights} >= {
        "approaching_target_date",
        "overdue_contributing_work",
        "upcoming_contributing_work",
    }
    assert summaries[approaching_goal.id].task_metrics.overdue == 1
    assert summaries[approaching_goal.id].task_metrics.upcoming == 1
    assert "approaching_target_date" not in {
        insight.code for insight in summaries[outside_goal.id].insights
    }


def test_completed_cancelled_and_paused_goals_do_not_generate_active_alerts(db):
    local_now = datetime.now(timezone.utc)
    inactive_goals = [
        add_goal(
            db,
            title="Completed goal",
            status="completed",
            target_date=(local_now.date() - timedelta(days=2)),
        ),
        add_goal(
            db,
            title="Cancelled goal",
            status="cancelled",
            target_date=(local_now.date() - timedelta(days=2)),
        ),
        add_goal(
            db,
            title="Paused goal",
            status="paused",
            target_date=(local_now.date() - timedelta(days=2)),
        ),
    ]
    for goal in inactive_goals:
        task = add_task(
            db,
            title=f"Overdue for {goal.title}",
            due_at=local_now - timedelta(days=1),
        )
        link_goal_task(db, goal, task)

    result = build_goal_intelligence(db, user_id=1)

    assert all(not goal.insights for goal in result.goals)


def test_active_goal_without_tasks_gets_no_action_plan_insight(db):
    goal = add_goal(db, title="No tasks yet", status="not_started")

    summary = build_goal_intelligence(db, user_id=1).goals[0]

    assert summary.id == goal.id
    assert summary.task_metrics.total == 0
    assert summary.resources == []
    assert summary.context_items == []
    assert [insight.code for insight in summary.insights] == ["no_action_plan"]


def test_resources_are_discovered_only_through_shared_goal_context(db):
    goal = add_goal(db, title="Write a book")
    shared_context = add_context(db, title="Writing preference")
    unrelated_context = add_context(db, title="Unrelated fact")
    related_resource = add_resource(
        db,
        title="Writing notes",
        content="Private full text should not be returned",
    )
    unrelated_resource = add_resource(db, title="Unrelated resource")
    link_goal_context(db, goal, shared_context)
    link_resource_context(db, related_resource, shared_context)
    link_resource_context(db, unrelated_resource, unrelated_context)
    db.commit()

    summary = build_goal_intelligence(db, user_id=1).goals[0]

    assert [resource.id for resource in summary.resources] == [related_resource.id]
    assert summary.resources[0].title == "Writing notes"
    assert not hasattr(summary.resources[0], "content")
    assert [item.id for item in summary.context_items] == [shared_context.id]


def test_cross_user_records_are_excluded_from_all_goal_joins(db):
    add_user(db, user_id=2, email="other-goal-owner@example.com")
    own_goal = add_goal(db, title="Own goal")
    other_goal = add_goal(db, title="Other goal", user_id=2)
    own_task = add_task(db, title="Own task")
    foreign_task = add_task(db, title="Foreign task", user_id=2)
    own_context = add_context(db, title="Own context")
    foreign_context = add_context(db, title="Foreign context", user_id=2)
    own_resource = add_resource(db, title="Own resource")
    foreign_resource = add_resource(db, title="Foreign resource", user_id=2)

    link_goal_task(db, own_goal, own_task)
    link_goal_task(db, own_goal, foreign_task)
    link_goal_task(db, other_goal, foreign_task)
    link_goal_context(db, own_goal, own_context)
    link_goal_context(db, own_goal, foreign_context)
    link_goal_context(db, other_goal, foreign_context)
    link_resource_context(db, own_resource, own_context)
    link_resource_context(db, foreign_resource, own_context)
    link_resource_context(db, own_resource, foreign_context)
    db.commit()

    result = build_goal_intelligence(db, user_id=1)

    assert [goal.id for goal in result.goals] == [own_goal.id]
    summary = result.goals[0]
    assert summary.task_metrics.total == 1
    assert summary.resources and [resource.id for resource in summary.resources] == [own_resource.id]
    assert [item.id for item in summary.context_items] == [own_context.id]


def test_empty_goals_returns_empty_snapshot(db):
    result = build_goal_intelligence(db, user_id=1)

    assert result.goals == []
    assert result.timezone == "UTC"
    assert result.generated_at.tzinfo is not None


def test_goal_intelligence_rejects_invalid_timezone(db):
    user = db.query(User).filter(User.id == 1).one()
    user.timezone = "Invalid/Timezone"
    db.commit()

    with pytest.raises(ValueError, match="timezone is invalid"):
        build_goal_intelligence(db, user_id=1)


def test_goal_and_resource_ordering_is_deterministic(db):
    goal_first = add_goal(db, title="First goal")
    goal_second = add_goal(db, title="Second goal")
    same_timestamp = datetime(2030, 1, 1, tzinfo=timezone.utc)
    context_z = add_context(db, title="Z context", created_at=same_timestamp)
    context_a = add_context(db, title="A context", created_at=same_timestamp)
    resource_z = add_resource(db, title="Z resource")
    resource_a = add_resource(db, title="A resource")
    link_goal_context(db, goal_first, context_z)
    link_goal_context(db, goal_first, context_a)
    link_resource_context(db, resource_z, context_z)
    link_resource_context(db, resource_a, context_z)
    db.commit()

    result = build_goal_intelligence(db, user_id=1)

    assert [goal.id for goal in result.goals] == [goal_first.id, goal_second.id]
    assert [item.id for item in result.goals[0].context_items] == [
        context_z.id,
        context_a.id,
    ]
    assert [resource.id for resource in result.goals[0].resources] == [
        resource_a.id,
        resource_z.id,
    ]


def test_goal_intelligence_association_query_count_is_bounded(db):
    now = datetime.now(timezone.utc)
    def add_associated_goal(index: int) -> None:
        goal = add_goal(db, title=f"Goal {index}")
        task = add_task(db, title=f"Task {index}", due_at=now + timedelta(days=2))
        context = add_context(db, title=f"Context {index}")
        resource = add_resource(db, title=f"Resource {index}")
        link_goal_task(db, goal, task)
        link_goal_context(db, goal, context)
        link_resource_context(db, resource, context)
        db.flush()

    def count_association_queries(action) -> int:
        statements = []

        def count_statement(
            connection,
            cursor,
            statement,
            parameters,
            execution_context,
            executemany,
        ):
            normalized = statement.lower()
            if any(
                table in normalized
                for table in ("goal_tasks", "goal_contexts", "resource_contexts")
            ):
                statements.append(normalized)

        engine = db.get_bind()
        sqlalchemy_event.listen(engine, "before_cursor_execute", count_statement)
        try:
            action()
        finally:
            sqlalchemy_event.remove(engine, "before_cursor_execute", count_statement)
        return len(statements)

    add_associated_goal(0)
    one_goal_queries = count_association_queries(
        lambda: build_goal_intelligence(db, user_id=1)
    )

    for index in range(1, 8):
        add_associated_goal(index)
    many_goal_queries = count_association_queries(
        lambda: build_goal_intelligence(db, user_id=1)
    )

    assert one_goal_queries == 3
    assert many_goal_queries == one_goal_queries


def test_goal_intelligence_endpoint_requires_authentication(client):
    response = client.get("/intelligence/goals")

    assert response.status_code == 401


def test_goal_intelligence_endpoint_returns_authenticated_user_snapshot(client):
    account = register_and_login(client, "goal-intelligence-api@example.com")
    response = client.get(
        "/intelligence/goals",
        headers=account["headers"],
    )

    assert response.status_code == 200
    assert response.json()["timezone"] == "UTC"
    assert response.json()["goals"] == []


def test_goal_intelligence_endpoint_isolates_each_authenticated_users_data(
    client,
    test_database,
):
    user_a = register_and_login(client, "goal-intelligence-a@example.com")
    user_b = register_and_login(client, "goal-intelligence-b@example.com")

    with test_database() as session:
        goal_a = add_goal(
            session,
            title="A private goal",
            user_id=user_a["user"]["id"],
            progress=31,
        )
        goal_b = add_goal(
            session,
            title="B private goal",
            user_id=user_b["user"]["id"],
            progress=72,
        )
        task_a = add_task(
            session,
            title="A contributing task",
            user_id=user_a["user"]["id"],
        )
        task_b = add_task(
            session,
            title="B contributing task",
            user_id=user_b["user"]["id"],
        )
        context_a = add_context(
            session,
            title="A private context",
            user_id=user_a["user"]["id"],
        )
        context_b = add_context(
            session,
            title="B private context",
            user_id=user_b["user"]["id"],
        )
        resource_a = add_resource(
            session,
            title="A private resource",
            user_id=user_a["user"]["id"],
            content="A private body",
        )
        resource_b = add_resource(
            session,
            title="B private resource",
            user_id=user_b["user"]["id"],
            content="B private body",
        )

        for goal, task, context, resource in (
            (goal_a, task_a, context_a, resource_a),
            (goal_b, task_b, context_b, resource_b),
        ):
            link_goal_task(session, goal, task)
            link_goal_context(session, goal, context)
            link_resource_context(session, resource, context)
        session.commit()
        record_ids = {
            "goal_a": goal_a.id,
            "goal_b": goal_b.id,
            "task_a": task_a.id,
            "task_b": task_b.id,
            "context_a": context_a.id,
            "context_b": context_b.id,
            "resource_a": resource_a.id,
            "resource_b": resource_b.id,
        }

    response_a = client.get(
        "/intelligence/goals",
        headers=user_a["headers"],
    )
    response_b = client.get(
        "/intelligence/goals",
        headers=user_b["headers"],
    )

    assert response_a.status_code == response_b.status_code == 200
    summary_a = response_a.json()["goals"]
    summary_b = response_b.json()["goals"]
    assert [goal["id"] for goal in summary_a] == [record_ids["goal_a"]]
    assert [goal["id"] for goal in summary_b] == [record_ids["goal_b"]]
    assert summary_a[0]["progress"] == 31
    assert summary_b[0]["progress"] == 72
    assert summary_a[0]["task_metrics"]["total"] == 1
    assert summary_b[0]["task_metrics"]["total"] == 1
    assert [item["id"] for item in summary_a[0]["context_items"]] == [
        record_ids["context_a"]
    ]
    assert [item["id"] for item in summary_b[0]["context_items"]] == [
        record_ids["context_b"]
    ]
    assert [item["id"] for item in summary_a[0]["resources"]] == [
        record_ids["resource_a"]
    ]
    assert [item["id"] for item in summary_b[0]["resources"]] == [
        record_ids["resource_b"]
    ]

    for (
        own_response,
        other_goal,
        other_task,
        other_context,
        other_resource,
        other_content,
    ) in (
        (
            response_a,
            "B private goal",
            "B contributing task",
            "B private context",
            "B private resource",
            "B private body",
        ),
        (
            response_b,
            "A private goal",
            "A contributing task",
            "A private context",
            "A private resource",
            "A private body",
        ),
    ):
        response_text = own_response.text
        for foreign_value in (
            other_goal,
            other_task,
            other_context,
            other_resource,
            other_content,
        ):
            assert foreign_value not in response_text
