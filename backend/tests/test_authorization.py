from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models.context import ContextItem
from app.models.event import Event
from app.models.goal import Goal
from app.models.reminder import Reminder
from app.models.resource import Resource
from app.models.task import Task
from app.models.user import User
from app.models.user_availability import UserAvailabilityWindow
from app.models.user_preferences import UserPreferences
from app.models.user_profile import UserProfile


@pytest.fixture
def test_database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    try:
        yield testing_session
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(test_database):
    existing_overrides = app.dependency_overrides.copy()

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
        app.dependency_overrides.update(existing_overrides)


def register_and_login(client, email):
    registration = client.post(
        "/auth/register",
        json={
            "name": "Isolation Test User",
            "email": email,
            "password": "Correct-Horse-Battery-1",
            "timezone": "UTC",
        },
    )
    assert registration.status_code == 201

    login = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": "Correct-Horse-Battery-1",
        },
    )
    assert login.status_code == 200
    return {
        "id": registration.json()["id"],
        "headers": {"Authorization": f"Bearer {login.json()['access_token']}"},
    }


def test_request_user_ids_cannot_change_authenticated_ownership(
    client,
    test_database,
):
    user_a = register_and_login(client, "payload-owner-a@example.com")
    user_b = register_and_login(client, "payload-owner-b@example.com")
    assert client.get("/auth/me", headers=user_b["headers"]).json()["id"] == (
        user_b["id"]
    )

    forged_owner = {"user_id": user_b["id"]}
    event_time = datetime(2032, 1, 2, 9, tzinfo=timezone.utc).isoformat()
    create_requests = [
        (
            "/tasks/",
            {**forged_owner, "title": "Forged task"},
            Task,
        ),
        (
            "/events/",
            {**forged_owner, "title": "Forged event", "starts_at": event_time},
            Event,
        ),
        (
            "/reminders/",
            {**forged_owner, "title": "Forged reminder", "remind_at": event_time},
            Reminder,
        ),
        (
            "/context/",
            {
                **forged_owner,
                "context_type": "fact",
                "title": "Forged context",
                "value": "Owner remains authenticated user",
            },
            ContextItem,
        ),
        (
            "/goals/",
            {**forged_owner, "title": "Forged goal"},
            Goal,
        ),
        (
            "/resources/",
            {**forged_owner, "title": "Forged resource"},
            Resource,
        ),
        (
            "/availability/",
            {
                **forged_owner,
                "weekday": 1,
                "start_time": "09:00",
                "end_time": "10:00",
            },
            UserAvailabilityWindow,
        ),
    ]

    created_records = []
    for path, payload, model in create_requests:
        response = client.post(path, headers=user_a["headers"], json=payload)
        assert response.status_code in {200, 201}, (path, response.text)
        created_records.append((path, model, response.json()["id"]))

    # Profile and preference schemas explicitly reject owner fields.
    assert (
        client.post(
            "/profile/",
            headers=user_a["headers"],
            json=forged_owner,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/preferences/",
            headers=user_a["headers"],
            json=forged_owner,
        ).status_code
        == 422
    )
    assert client.post("/profile/", headers=user_a["headers"], json={}).status_code == 201
    assert (
        client.post("/preferences/", headers=user_a["headers"], json={}).status_code
        == 201
    )

    update_requests = [
        (path.rstrip("/") + f"/{record_id}", model)
        for path, model, record_id in created_records
        if path != "/availability/"
    ]
    for path, model in update_requests:
        response = client.patch(
            path,
            headers=user_a["headers"],
            json={**forged_owner, "title": "Updated by authenticated owner"},
        )
        assert response.status_code == 200, (path, response.text)

    availability_path, _, availability_id = created_records[-1]
    availability_update = client.patch(
        availability_path + str(availability_id),
        headers=user_a["headers"],
        json={**forged_owner, "weekday": 2},
    )
    assert availability_update.status_code == 200

    # Profile and preference update schemas also reject attempted owner changes.
    assert (
        client.patch(
            "/profile/",
            headers=user_a["headers"],
            json={**forged_owner, "about": "Updated"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/preferences/",
            headers=user_a["headers"],
            json={**forged_owner, "preferred_locale": "en-GB"},
        ).status_code
        == 422
    )

    with test_database() as db:
        for _path, model, record_id in created_records:
            record = db.query(model).filter(model.id == record_id).one()
            assert record.user_id == user_a["id"]

        profile = db.query(UserProfile).filter_by(user_id=user_a["id"]).one()
        preferences = db.query(UserPreferences).filter_by(user_id=user_a["id"]).one()
        assert profile.user_id == user_a["id"]
        assert preferences.user_id == user_a["id"]
        assert db.query(User).filter(User.id == user_b["id"]).count() == 1
