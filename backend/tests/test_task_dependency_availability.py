from datetime import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event as sqlalchemy_event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SQLAlchemySession, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models import Task, TaskDependency, User, UserAvailabilityWindow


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


def register_and_login(client: TestClient, email: str):
    registration = client.post(
        "/auth/register",
        json={
            "name": "Foundation Test User",
            "email": email,
            "password": "Correct-Horse-Battery-1",
            "timezone": "America/Los_Angeles",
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


def create_task(client: TestClient, headers: dict[str, str], title: str) -> dict:
    response = client.post(
        "/tasks/",
        headers=headers,
        json={"title": title},
    )
    assert response.status_code == 200
    return response.json()


def create_dependency(
    client: TestClient,
    headers: dict[str, str],
    task_id: int,
    prerequisite_id: int,
):
    return client.post(
        f"/tasks/{task_id}/dependencies",
        headers=headers,
        json={"depends_on_task_id": prerequisite_id},
    )


def create_window(
    client: TestClient,
    headers: dict[str, str],
    *,
    weekday: int,
    start_time: str,
    end_time: str,
):
    return client.post(
        "/availability/",
        headers=headers,
        json={
            "weekday": weekday,
            "start_time": start_time,
            "end_time": end_time,
        },
    )


def test_task_estimated_duration_create_update_and_clear(client):
    account = register_and_login(client, "duration@example.com")

    omitted = create_task(client, account["headers"], "Unestimated task")
    assert omitted["estimated_duration_minutes"] is None

    created = client.post(
        "/tasks/",
        headers=account["headers"],
        json={"title": "Estimated task", "estimated_duration_minutes": 45},
    )
    assert created.status_code == 200
    assert created.json()["estimated_duration_minutes"] == 45

    updated = client.patch(
        f"/tasks/{created.json()['id']}",
        headers=account["headers"],
        json={"estimated_duration_minutes": 90},
    )
    assert updated.status_code == 200
    assert updated.json()["estimated_duration_minutes"] == 90

    cleared = client.patch(
        f"/tasks/{created.json()['id']}",
        headers=account["headers"],
        json={"estimated_duration_minutes": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["estimated_duration_minutes"] is None


@pytest.mark.parametrize("duration", [0, -1, 1.5, True])
def test_task_estimated_duration_rejects_non_positive_or_non_integer_values(
    client,
    duration,
):
    account = register_and_login(client, f"duration-invalid-{duration}@example.com")

    response = client.post(
        "/tasks/",
        headers=account["headers"],
        json={"title": "Invalid duration", "estimated_duration_minutes": duration},
    )

    assert response.status_code == 422


def test_task_duration_database_check_rejects_zero(test_database):
    with test_database() as db:
        user = User(
            name="Database User",
            email="duration-db@example.com",
            timezone="UTC",
        )
        db.add(user)
        db.flush()
        db.add(
            Task(
                user_id=user.id,
                title="Invalid duration",
                estimated_duration_minutes=0,
            )
        )
        with pytest.raises(IntegrityError, match="ck_tasks_estimated_duration_positive"):
            db.commit()
        db.rollback()


def test_task_dependencies_prevent_self_duplicates_and_support_removal(client):
    account = register_and_login(client, "dependency-crud@example.com")
    dependent = create_task(client, account["headers"], "Dependent task")
    prerequisite = create_task(client, account["headers"], "Prerequisite task")

    self_dependency = client.post(
        f"/tasks/{dependent['id']}/dependencies",
        headers=account["headers"],
        json={"depends_on_task_id": dependent["id"]},
    )
    assert self_dependency.status_code == 422

    dependency_path = f"/tasks/{dependent['id']}/dependencies"
    payload = {"depends_on_task_id": prerequisite["id"]}
    created = client.post(dependency_path, headers=account["headers"], json=payload)
    assert created.status_code == 201
    assert created.json() == {
        "task_id": dependent["id"],
        "depends_on_task_id": prerequisite["id"],
    }

    duplicate = client.post(dependency_path, headers=account["headers"], json=payload)
    assert duplicate.status_code == 409

    listed = client.get(dependency_path, headers=account["headers"])
    assert listed.status_code == 200
    assert [item["depends_on_task_id"] for item in listed.json()] == [
        prerequisite["id"]
    ]

    deleted = client.delete(
        f"{dependency_path}/{prerequisite['id']}",
        headers=account["headers"],
    )
    assert deleted.status_code == 200
    assert client.get(dependency_path, headers=account["headers"]).json() == []


def test_task_dependency_rejects_direct_cycle(client):
    account = register_and_login(client, "dependency-direct-cycle@example.com")
    task_a = create_task(client, account["headers"], "Task A")
    task_b = create_task(client, account["headers"], "Task B")

    forward = create_dependency(
        client,
        account["headers"],
        task_a["id"],
        task_b["id"],
    )
    assert forward.status_code == 201

    reverse = create_dependency(
        client,
        account["headers"],
        task_b["id"],
        task_a["id"],
    )
    assert reverse.status_code == 409
    assert "circular" in reverse.json()["detail"].lower()
    assert client.get(
        f"/tasks/{task_b['id']}/dependencies",
        headers=account["headers"],
    ).json() == []


def test_task_dependency_rejects_indirect_cycle(client):
    account = register_and_login(client, "dependency-indirect-cycle@example.com")
    task_a = create_task(client, account["headers"], "Task A")
    task_b = create_task(client, account["headers"], "Task B")
    task_c = create_task(client, account["headers"], "Task C")

    assert create_dependency(
        client,
        account["headers"],
        task_a["id"],
        task_b["id"],
    ).status_code == 201
    assert create_dependency(
        client,
        account["headers"],
        task_b["id"],
        task_c["id"],
    ).status_code == 201

    cycle = create_dependency(
        client,
        account["headers"],
        task_c["id"],
        task_a["id"],
    )
    assert cycle.status_code == 409
    assert "circular" in cycle.json()["detail"].lower()


def test_task_dependency_allows_chains_branches_and_independent_graphs(client):
    account = register_and_login(client, "dependency-valid-graphs@example.com")
    tasks = {
        title: create_task(client, account["headers"], title)
        for title in ("A", "B", "C", "D", "E", "F")
    }

    valid_edges = [
        ("A", "B"),
        ("B", "C"),
        ("A", "D"),
        ("D", "C"),
        ("E", "F"),
    ]
    for dependent, prerequisite in valid_edges:
        response = create_dependency(
            client,
            account["headers"],
            tasks[dependent]["id"],
            tasks[prerequisite]["id"],
        )
        assert response.status_code == 201

    dependencies_a = client.get(
        f"/tasks/{tasks['A']['id']}/dependencies",
        headers=account["headers"],
    )
    dependencies_e = client.get(
        f"/tasks/{tasks['E']['id']}/dependencies",
        headers=account["headers"],
    )
    assert [item["depends_on_task_id"] for item in dependencies_a.json()] == [
        tasks["B"]["id"],
        tasks["D"]["id"],
    ]
    assert [item["depends_on_task_id"] for item in dependencies_e.json()] == [
        tasks["F"]["id"]
    ]


def test_task_dependency_database_enforces_self_and_same_owner_constraints(
    client,
    test_database,
):
    user_a = register_and_login(client, "dependency-db-a@example.com")
    user_b = register_and_login(client, "dependency-db-b@example.com")
    task_a = create_task(client, user_a["headers"], "A task")
    task_b = create_task(client, user_b["headers"], "B task")

    with test_database() as db:
        assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
        with pytest.raises(IntegrityError, match="ck_task_dependencies_not_self"):
            db.add(
                TaskDependency(
                    user_id=user_a["user"]["id"],
                    task_id=task_a["id"],
                    depends_on_task_id=task_a["id"],
                )
            )
            db.commit()
        db.rollback()

        with pytest.raises(IntegrityError):
            db.add(
                TaskDependency(
                    user_id=user_a["user"]["id"],
                    task_id=task_a["id"],
                    depends_on_task_id=task_b["id"],
                )
            )
            db.commit()
        db.rollback()


@pytest.mark.parametrize("delete_role", ["dependent", "prerequisite"])
def test_task_deletion_cascades_dependency_rows(
    client,
    test_database,
    delete_role,
):
    account = register_and_login(client, f"dependency-cascade-{delete_role}@example.com")
    dependent = create_task(client, account["headers"], "Dependent")
    prerequisite = create_task(client, account["headers"], "Prerequisite")
    created = client.post(
        f"/tasks/{dependent['id']}/dependencies",
        headers=account["headers"],
        json={"depends_on_task_id": prerequisite["id"]},
    )
    assert created.status_code == 201

    task_id = dependent["id"] if delete_role == "dependent" else prerequisite["id"]
    with test_database() as db:
        assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
        result = db.execute(delete(Task).where(Task.id == task_id))
        assert result.rowcount == 1
        db.commit()
        assert db.query(TaskDependency).count() == 0


def test_task_dependencies_enforce_cross_user_isolation(client):
    user_a = register_and_login(client, "dependency-api-a@example.com")
    user_b = register_and_login(client, "dependency-api-b@example.com")
    task_a = create_task(client, user_a["headers"], "A task")
    task_b = create_task(client, user_b["headers"], "B task")

    response = client.post(
        f"/tasks/{task_a['id']}/dependencies",
        headers=user_a["headers"],
        json={"depends_on_task_id": task_b["id"]},
    )
    assert response.status_code == 404

    response = client.get(
        f"/tasks/{task_b['id']}/dependencies",
        headers=user_a["headers"],
    )
    assert response.status_code == 404

    response = client.delete(
        f"/tasks/{task_a['id']}/dependencies/{task_b['id']}",
        headers=user_a["headers"],
    )
    assert response.status_code == 404


def test_availability_windows_allow_valid_and_adjacent_ranges(client):
    account = register_and_login(client, "availability-valid@example.com")

    morning = create_window(
        client,
        account["headers"],
        weekday=0,
        start_time="09:00:00",
        end_time="12:00:00",
    )
    adjacent = create_window(
        client,
        account["headers"],
        weekday=0,
        start_time="12:00:00",
        end_time="13:00:00",
    )

    assert morning.status_code == adjacent.status_code == 201
    listed = client.get("/availability/", headers=account["headers"])
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [
        morning.json()["id"],
        adjacent.json()["id"],
    ]


def test_availability_rejects_invalid_weekday_time_range_and_timezone(client):
    account = register_and_login(client, "availability-invalid@example.com")
    invalid_payloads = [
        {"weekday": -1, "start_time": "09:00", "end_time": "10:00"},
        {"weekday": 7, "start_time": "09:00", "end_time": "10:00"},
        {"weekday": 1, "start_time": "10:00", "end_time": "10:00"},
        {"weekday": 1, "start_time": "11:00", "end_time": "10:00"},
        {
            "weekday": 1,
            "start_time": "09:00:00+02:00",
            "end_time": "10:00:00+02:00",
        },
    ]

    for payload in invalid_payloads:
        response = client.post(
            "/availability/",
            headers=account["headers"],
            json=payload,
        )
        assert response.status_code == 422


def test_availability_rejects_duplicate_and_overlapping_windows(client):
    account = register_and_login(client, "availability-overlap@example.com")
    first = create_window(
        client,
        account["headers"],
        weekday=2,
        start_time="09:00",
        end_time="12:00",
    )
    assert first.status_code == 201

    duplicate = create_window(
        client,
        account["headers"],
        weekday=2,
        start_time="09:00",
        end_time="12:00",
    )
    assert duplicate.status_code == 409

    overlap = create_window(
        client,
        account["headers"],
        weekday=2,
        start_time="11:00",
        end_time="13:00",
    )
    assert overlap.status_code == 409


def test_availability_update_checks_overlap_and_preserves_adjacent_windows(client):
    account = register_and_login(client, "availability-update@example.com")
    first = create_window(
        client,
        account["headers"],
        weekday=3,
        start_time="09:00",
        end_time="11:00",
    )
    second = create_window(
        client,
        account["headers"],
        weekday=3,
        start_time="11:00",
        end_time="12:00",
    )
    assert first.status_code == second.status_code == 201

    overlap_update = client.patch(
        f"/availability/{second.json()['id']}",
        headers=account["headers"],
        json={"start_time": "10:30"},
    )
    assert overlap_update.status_code == 409

    adjacent_update = client.patch(
        f"/availability/{second.json()['id']}",
        headers=account["headers"],
        json={"start_time": "12:00", "end_time": "13:00"},
    )
    assert adjacent_update.status_code == 200
    assert adjacent_update.json()["start_time"] == "12:00:00"


def test_availability_windows_are_isolated_by_user(client):
    user_a = register_and_login(client, "availability-user-a@example.com")
    user_b = register_and_login(client, "availability-user-b@example.com")
    window_a = create_window(
        client,
        user_a["headers"],
        weekday=1,
        start_time="09:00",
        end_time="10:00",
    )
    window_b = create_window(
        client,
        user_b["headers"],
        weekday=1,
        start_time="14:00",
        end_time="15:00",
    )

    listed_a = client.get("/availability/", headers=user_a["headers"])
    assert [item["id"] for item in listed_a.json()] == [window_a.json()["id"]]

    assert (
        client.patch(
            f"/availability/{window_b.json()['id']}",
            headers=user_a["headers"],
            json={"start_time": "13:00"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/availability/{window_b.json()['id']}",
            headers=user_a["headers"],
        ).status_code
        == 404
    )
    assert client.get("/availability/", headers=user_b["headers"]).json()[0]["id"] == window_b.json()["id"]


def test_availability_metadata_uses_migration_composite_index():
    indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in UserAvailabilityWindow.__table__.indexes
    }

    assert indexes == {
        "ix_user_availability_user_weekday_start": (
            "user_id",
            "weekday",
            "start_time",
        ),
    }


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_task_crud_commit_failures_rollback_and_propagate(
    client,
    monkeypatch,
    operation,
):
    account = register_and_login(client, f"task-commit-{operation}@example.com")
    task = None
    if operation != "create":
        task = create_task(client, account["headers"], "Existing task")

    failure = IntegrityError(
        "Task mutation statement",
        {},
        Exception("unexpected task database failure"),
    )
    rollback_calls = []
    original_rollback = SQLAlchemySession.rollback

    def fail_commit(session):
        raise failure

    def record_rollback(session):
        rollback_calls.append(True)
        return original_rollback(session)

    monkeypatch.setattr(SQLAlchemySession, "commit", fail_commit)
    monkeypatch.setattr(SQLAlchemySession, "rollback", record_rollback)

    with pytest.raises(IntegrityError) as raised:
        if operation == "create":
            client.post(
                "/tasks/",
                headers=account["headers"],
                json={"title": "Task whose commit fails"},
            )
        elif operation == "update":
            client.patch(
                f"/tasks/{task['id']}",
                headers=account["headers"],
                json={"title": "Updated task"},
            )
        else:
            client.delete(
                f"/tasks/{task['id']}",
                headers=account["headers"],
            )

    assert raised.value is failure
    assert len(rollback_calls) == 1


def test_unexpected_integrity_errors_are_rolled_back_and_propagated(
    client,
    monkeypatch,
):
    account = register_and_login(client, "unexpected-commit@example.com")
    task = create_task(client, account["headers"], "Task")
    prerequisite = create_task(client, account["headers"], "Prerequisite")
    rollback_calls = []
    original_rollback = SQLAlchemySession.rollback

    def fail_commit(session):
        raise IntegrityError(
            "INSERT statement",
            {},
            Exception("unexpected foreign key failure"),
        )

    def record_rollback(session):
        rollback_calls.append(True)
        return original_rollback(session)

    monkeypatch.setattr(SQLAlchemySession, "commit", fail_commit)
    monkeypatch.setattr(SQLAlchemySession, "rollback", record_rollback)

    with pytest.raises(IntegrityError, match="unexpected foreign key failure"):
        client.post(
            f"/tasks/{task['id']}/dependencies",
            headers=account["headers"],
            json={"depends_on_task_id": prerequisite["id"]},
        )

    with pytest.raises(IntegrityError, match="unexpected foreign key failure"):
        create_window(
            client,
            account["headers"],
            weekday=4,
            start_time="09:00",
            end_time="10:00",
        )

    assert len(rollback_calls) == 2


def test_new_foundation_endpoints_require_authentication(client):
    responses = [
        client.get("/availability/"),
        client.post(
            "/availability/",
            json={"weekday": 0, "start_time": "09:00", "end_time": "10:00"},
        ),
        client.post(
            "/tasks/1/dependencies",
            json={"depends_on_task_id": 2},
        ),
        client.get("/tasks/1/dependencies"),
        client.delete("/tasks/1/dependencies/2"),
    ]

    assert [response.status_code for response in responses] == [401] * len(responses)
