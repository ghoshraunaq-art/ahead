from datetime import datetime, timezone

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
from app.models.user import User


@pytest.fixture
def database():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        db.add(User(id=1, name="Assistant User", email="assistant@example.test", timezone="UTC"))
        db.commit()
    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(database):
    previous = app.dependency_overrides.copy()

    def override_get_db():
        db = database()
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


def auth():
    return {"Authorization": f"Bearer {create_access_token(1)}"}


def test_intake_extracts_multiple_tasks_without_writing(client, database):
    response = client.post(
        "/assistant/intake",
        headers=auth(),
        json={
            "message": (
                "- Send proposal 2035-05-01T09:00:00+05:30\n"
                "Call the dentist; priority: high Review budget"
            ),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["requires_confirmation"] is True
    assert [item["title"] for item in body["items"]] == [
        "Send proposal",
        "Call the dentist",
        "Review budget",
    ]
    assert body["items"][0]["due_at"] == "2035-05-01T03:30:00Z"
    assert body["items"][1]["clarification"] is None
    assert body["items"][2]["priority"] == "high"
    with database() as db:
        assert db.query(Task).count() == 0


def test_intake_marks_ambiguous_deadline_for_clarification(client):
    response = client.post(
        "/assistant/intake", headers=auth(), json={"message": "Finish report tomorrow"},
    )

    assert response.status_code == 200
    assert response.json()["clarifications"] == [
        "Please confirm an exact ISO date/time and timezone for this deadline."
    ]


def test_confirmation_is_required_before_persistence(client, database):
    response = client.post(
        "/assistant/confirm",
        headers=auth(),
        json={"confirmed": False, "items": [{"title": "Do not save"}]},
    )

    assert response.status_code == 400
    with database() as db:
        assert db.query(Task).count() == 0


def test_confirmed_items_create_owned_tasks(client, database):
    response = client.post(
        "/assistant/confirm",
        headers=auth(),
        json={
            "confirmed": True,
            "items": [{
                "title": "Prepare demo",
                "due_at": "2035-05-01T09:00:00+00:00",
                "priority": "high",
            }],
        },
    )

    assert response.status_code == 201
    assert response.json()["created_tasks"][0]["user_id"] == 1
    with database() as db:
        task = db.query(Task).one()
        assert task.title == "Prepare demo"
        assert task.priority == "high"
        assert task.original_due_at == datetime(2035, 5, 1, 9)


def test_assistant_requires_authentication(client):
    assert client.post("/assistant/intake", json={"message": "Plan the week"}).status_code == 401


def test_paragraph_intake_classifies_events_and_routines(client):
    response = client.post(
        "/assistant/intake",
        headers=auth(),
        json={
            "message": (
                "Meet the design team 2035-06-01T10:00:00Z. "
                "Every Monday review the weekly plan. "
                "Buy printer paper by 2035-06-02T18:00:00Z."
            ),
        },
    )

    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["kind"] for item in items] == ["event", "routine", "task"]
    assert items[1]["recurrence"] == "recurring"


def test_routine_intake_extracts_weekdays_time_and_duration(client):
    response = client.post(
        "/assistant/intake",
        headers=auth(),
        json={"message": "I study DSA every Monday and Wednesday at 6 PM for two hours."},
    )
    item = response.json()["items"][0]
    assert item["kind"] == "routine"
    assert item["weekdays"] == [0, 2]
    assert item["start_time"] == "18:00:00"
    assert item["end_time"] == "20:00:00"


def test_ambiguous_routine_requests_clarification(client):
    response = client.post(
        "/assistant/intake", headers=auth(),
        json={"message": "I exercise every morning"},
    )
    body = response.json()
    assert body["items"][0]["kind"] == "routine"
    assert body["clarifications"]


def test_conversation_context_is_user_scoped(client):
    created = client.post("/assistant/conversations", headers=auth())
    assert created.status_code == 200
    conversation_id = created.json()["conversation_id"]

    intake = client.post(
        "/assistant/intake",
        headers=auth(),
        json={"conversation_id": conversation_id, "message": "Plan my week"},
    )
    assert intake.status_code == 200
    assert intake.json()["conversation_id"] == conversation_id

    edited = client.patch(
        f"/assistant/conversations/{conversation_id}/draft",
        headers=auth(),
        json={"items": [{"kind": "task", "title": "Plan the week"}]},
    )
    assert edited.status_code == 200
    assert edited.json()["items"][0]["title"] == "Plan the week"


def test_confirmed_events_are_created_transactionally(client, database):
    response = client.post(
        "/assistant/confirm",
        headers=auth(),
        json={
            "confirmed": True,
            "events": [{
                "title": "Design review",
                "starts_at": "2035-06-01T10:00:00Z",
                "ends_at": "2035-06-01T11:00:00Z",
            }],
        },
    )

    assert response.status_code == 201
    assert response.json()["created_events"][0]["title"] == "Design review"


def test_confirmed_routines_are_persisted(client, database):
    response = client.post(
        "/assistant/confirm",
        headers=auth(),
        json={
            "confirmed": True,
            "routines": [{
                "title": "Review weekly plan",
                "weekdays": [0, 2, 4],
                "start_time": "18:00:00",
                "timezone": "UTC",
            }],
        },
    )

    assert response.status_code == 201
    assert response.json()["created_routines"][0]["title"] == "Review weekly plan"
    with database() as db:
        assert db.query(Task).count() == 0


def test_mixed_confirmation_persists_task_event_and_routine(client):
    response = client.post(
        "/assistant/confirm",
        headers=auth(),
        json={
            "confirmed": True,
            "items": [{"title": "Buy books"}],
            "events": [{"title": "Review", "starts_at": "2035-06-01T10:00:00Z"}],
            "routines": [{"title": "Exercise", "weekdays": [1], "start_time": "18:00:00", "timezone": "UTC"}],
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert len(body["created_tasks"]) == 1
    assert len(body["created_events"]) == 1
    assert len(body["created_routines"]) == 1


def test_invalid_routine_confirmation_does_not_write(client, database):
    response = client.post(
        "/assistant/confirm",
        headers=auth(),
        json={"confirmed": True, "routines": [{"title": "Missing weekdays", "start_time": "09:00:00"}]},
    )
    assert response.status_code == 422
    with database() as db:
        assert db.query(Task).count() == 0


def test_routine_confirmation_requires_authentication(client):
    response = client.post(
        "/assistant/confirm",
        json={"confirmed": True, "routines": [{"title": "Exercise", "weekdays": [1], "start_time": "18:00:00"}]},
    )
    assert response.status_code == 401


def test_duplicate_routine_confirmation_is_idempotent(client, database):
    payload = {"confirmed": True, "routines": [{"title": "Exercise", "weekdays": [1], "start_time": "18:00:00", "timezone": "UTC"}]}
    assert client.post("/assistant/confirm", headers=auth(), json=payload).status_code == 201
    second = client.post("/assistant/confirm", headers=auth(), json=payload)
    assert second.status_code == 201
    assert second.json()["created_routines"] == []
    from app.models.routine import Routine
    with database() as db:
        assert db.query(Routine).count() == 1


def test_mixed_confirmation_rolls_back_when_category_validation_fails(client, database):
    response = client.post(
        "/assistant/confirm",
        headers=auth(),
        json={
            "confirmed": True,
            "items": [{"title": "Should roll back", "category_id": 999}],
            "routines": [{"title": "Also roll back", "weekdays": [1], "start_time": "18:00:00"}],
        },
    )
    assert response.status_code == 404
    from app.models.routine import Routine
    with database() as db:
        assert db.query(Task).count() == 0
        assert db.query(Routine).count() == 0
