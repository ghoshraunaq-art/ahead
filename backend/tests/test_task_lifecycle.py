from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models.task import Task
from app.models.task_category import TaskCategory
from app.models.task_lifecycle_event import TaskLifecycleEvent
from app.models.task_dependency import TaskDependency
from app.models.user import User


@pytest.fixture
def test_database():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        db.add_all([
            User(id=1, name="One", email="one@example.test", timezone="UTC"),
            User(id=2, name="Two", email="two@example.test", timezone="Asia/Kolkata"),
        ])
        db.commit()
    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(test_database):
    previous = app.dependency_overrides.copy()

    def override_get_db():
        db = test_database()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def auth(user_id=1):
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def test_category_crud_normalizes_names_and_enforces_user_scope(client):
    created = client.post("/tasks/categories", headers=auth(), json={"name": "  Gradual  "})
    assert created.status_code == 201
    category_id = created.json()["id"]
    assert created.json()["name"] == "Gradual"

    duplicate = client.post("/tasks/categories", headers=auth(), json={"name": "GRADUAL"})
    assert duplicate.status_code == 409
    other_user = client.patch(
        f"/tasks/categories/{category_id}", headers=auth(2), json={"name": "Other"},
    )
    assert other_user.status_code == 404
    assert client.get("/tasks/categories", headers=auth(2)).json() == []


def test_category_assignment_rejects_another_users_category(client):
    category = client.post("/tasks/categories", headers=auth(2), json={"name": "Private"}).json()
    response = client.post(
        "/tasks/", headers=auth(), json={"title": "Task", "category_id": category["id"]},
    )
    assert response.status_code == 404


def test_rescheduling_preserves_original_deadline_and_history(client):
    original = "2035-01-02T09:00:00Z"
    created = client.post("/tasks/", headers=auth(), json={"title": "Study", "due_at": original})
    assert created.status_code == 200
    task_id = created.json()["id"]

    moved = client.post(
        f"/tasks/{task_id}/reschedule", headers=auth(),
        json={"due_at": "2035-01-05T09:00:00+00:00", "reason": "More time"},
    )
    assert moved.status_code == 200
    assert moved.json()["original_due_at"] == original
    assert moved.json()["due_at"].startswith("2035-01-05T09:00:00")
    history = client.get(f"/tasks/{task_id}/history", headers=auth()).json()
    assert len(history) == 1
    assert history[0]["event_type"] == "rescheduled"
    assert history[0]["previous_due_at"] == original
    assert history[0]["reason"] == "More time"


def test_same_instant_different_offset_does_not_create_reschedule_event(client):
    created = client.post(
        "/tasks/", headers=auth(), json={"title": "Task", "due_at": "2035-01-02T09:00:00Z"},
    ).json()
    response = client.post(
        f"/tasks/{created['id']}/reschedule", headers=auth(),
        json={"due_at": "2035-01-02T14:30:00+05:30"},
    )
    assert response.status_code == 200
    assert client.get(f"/tasks/{created['id']}/history", headers=auth()).json() == []


def test_terminal_task_allows_noop_edit_but_rejects_deadline_change(client):
    task = client.post(
        "/tasks/", headers=auth(),
        json={"title": "Done", "due_at": "2035-01-02T09:00:00Z"},
    ).json()
    client.patch(f"/tasks/{task['id']}", headers=auth(), json={"status": "completed"})
    no_op = client.patch(
        f"/tasks/{task['id']}", headers=auth(),
        json={"title": "Still done", "due_at": "2035-01-02T09:00:00+00:00"},
    )
    assert no_op.status_code == 200
    changed = client.patch(
        f"/tasks/{task['id']}", headers=auth(),
        json={"due_at": "2035-01-03T09:00:00Z"},
    )
    assert changed.status_code == 409


def test_completion_and_cancellation_are_distinct_and_history_survives_reopen(client):
    task_id = client.post("/tasks/", headers=auth(), json={"title": "Complete me"}).json()["id"]
    completed = client.patch(
        f"/tasks/{task_id}", headers=auth(), json={"status": "completed"},
    ).json()
    assert completed["completed_at"] is not None
    reopened = client.patch(
        f"/tasks/{task_id}", headers=auth(), json={"status": "pending"},
    ).json()
    assert reopened["completed_at"] is None
    canceled_id = client.post("/tasks/", headers=auth(), json={"title": "Cancel me"}).json()["id"]
    canceled = client.patch(
        f"/tasks/{canceled_id}", headers=auth(),
        json={"status": "cancelled", "cancellation_reason": "No longer needed"},
    ).json()
    assert canceled["cancelled_at"] is not None
    assert canceled["completed_at"] is None
    history = client.get(f"/tasks/{task_id}/history", headers=auth()).json()
    assert [event["new_status"] for event in history] == ["completed", "pending"]


def test_task_analytics_uses_real_rows_and_authenticated_owner(client):
    category = client.post("/tasks/categories", headers=auth(), json={"name": "Urgent"}).json()
    due = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    overdue = client.post(
        "/tasks/", headers=auth(), json={"title": "Overdue", "due_at": due, "category_id": category["id"]},
    ).json()["id"]
    completed = client.post("/tasks/", headers=auth(), json={"title": "Done"}).json()["id"]
    client.patch(f"/tasks/{completed}", headers=auth(), json={"status": "completed"})
    assert client.get("/tasks/analytics", headers=auth()).json()["overdue"] == 1
    client.patch(f"/tasks/{overdue}", headers=auth(), json={"status": "cancelled"})

    response = client.get("/tasks/analytics?granularity=weekly", headers=auth())
    assert response.status_code == 200
    data = response.json()
    assert data["total_tasks_created"] == 2
    assert data["completed"] == 1
    assert data["cancelled"] == 1
    assert data["overdue"] == 0
    assert data["completion_percentage"] == 100.0
    assert data["categories"][0]["category_name"] == "Urgent"
    assert sum(bucket["completed"] for bucket in data["history"]) == 1
    assert client.get("/tasks/analytics", headers=auth(2)).json()["total_tasks_created"] == 0


def test_delete_is_soft_and_history_remains_queryable(client, test_database):
    task_id = client.post("/tasks/", headers=auth(), json={"title": "Retained"}).json()["id"]
    client.patch(f"/tasks/{task_id}", headers=auth(), json={"status": "completed"})
    assert client.delete(f"/tasks/{task_id}", headers=auth()).status_code == 200
    assert client.get("/tasks/", headers=auth()).json() == []
    assert client.get(f"/tasks/{task_id}/history", headers=auth()).json()[-1]["event_type"] == "deleted"
    with test_database() as db:
        assert db.query(Task).filter(Task.id == task_id).one().deleted_at is not None
        assert db.query(TaskLifecycleEvent).filter(TaskLifecycleEvent.task_id == task_id).count() == 2


def test_categories_require_reassignment_before_delete(client):
    category = client.post("/tasks/categories", headers=auth(), json={"name": "Pinned"}).json()
    client.post("/tasks/", headers=auth(), json={"title": "Task", "category_id": category["id"]})
    response = client.delete(f"/tasks/categories/{category['id']}", headers=auth())
    assert response.status_code == 409


def test_repeated_reschedules_update_one_task_and_keep_first_deadline(client, test_database):
    first_due = "2035-01-02T09:00:00Z"
    task_id = client.post(
        "/tasks/", headers=auth(), json={"title": "One task", "due_at": first_due},
    ).json()["id"]
    for day in (4, 8, 12):
        response = client.post(
            f"/tasks/{task_id}/reschedule", headers=auth(),
            json={"due_at": f"2035-01-{day:02d}T09:00:00Z"},
        )
        assert response.status_code == 200
        assert response.json()["original_due_at"] == first_due
    with test_database() as db:
        assert db.query(Task).count() == 1
        assert db.query(TaskLifecycleEvent).filter_by(event_type="rescheduled").count() == 3


def test_task_with_dependencies_cannot_be_soft_deleted(client, test_database):
    first = client.post("/tasks/", headers=auth(), json={"title": "First"}).json()
    second = client.post("/tasks/", headers=auth(), json={"title": "Second"}).json()
    linked = client.post(
        f"/tasks/{second['id']}/dependencies", headers=auth(),
        json={"depends_on_task_id": first["id"]},
    )
    assert linked.status_code == 201
    response = client.delete(f"/tasks/{first['id']}", headers=auth())
    assert response.status_code == 409
    with test_database() as db:
        assert db.query(Task).filter_by(id=first["id"]).one().deleted_at is None
        assert db.query(TaskDependency).count() == 1


def test_soft_deleted_task_cannot_be_used_for_new_dependencies(client):
    removed = client.post("/tasks/", headers=auth(), json={"title": "Removed"}).json()
    active = client.post("/tasks/", headers=auth(), json={"title": "Active"}).json()
    assert client.delete(f"/tasks/{removed['id']}", headers=auth()).status_code == 200

    response = client.post(
        f"/tasks/{removed['id']}/dependencies", headers=auth(),
        json={"depends_on_task_id": active["id"]},
    )
    assert response.status_code == 404


def test_task_management_endpoints_require_authentication(client):
    for method, path in [
        ("get", "/tasks/categories"), ("get", "/tasks/analytics"),
        ("post", "/tasks/"),
    ]:
        response = getattr(client, method)(path)
        assert response.status_code == 401
