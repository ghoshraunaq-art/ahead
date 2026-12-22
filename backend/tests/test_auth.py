from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.core.security import verify_password
from app.models.context import ContextItem
from app.models.context_links import EventContext, ReminderContext, TaskContext
from app.models.event import Event
from app.models.reminder import Reminder
from app.models.task import Task
from app.models.user import User


@pytest.fixture
def test_database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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


def registration_payload(email: str) -> dict[str, str]:
    return {
        "name": "Test User",
        "email": email,
        "password": "Correct-Horse-Battery-1",
        "timezone": "UTC",
    }


def register_user(client: TestClient, email: str) -> dict:
    response = client.post(
        "/auth/register",
        json=registration_payload(email),
    )
    assert response.status_code == 201
    return response.json()


def login_user(
    client: TestClient,
    email: str,
    password: str = "Correct-Horse-Battery-1",
):
    return client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )


def test_registration_returns_created_user_and_stores_password_hash(
    client,
    test_database,
):
    password = "Correct-Horse-Battery-1"
    response = client.post(
        "/auth/register",
        json={
            **registration_payload("New.User@example.com"),
            "password": password,
        },
    )

    assert response.status_code == 201
    response_data = response.json()
    assert response_data["email"] == "new.user@example.com"
    assert "password_hash" not in response_data

    with test_database() as db:
        user = db.query(User).filter(User.email == response_data["email"]).one()

        assert user.password_hash is not None
        assert user.password_hash != password
        assert verify_password(password, user.password_hash)


def test_registration_rejects_duplicate_email(client):
    register_user(client, "duplicate@example.com")

    response = client.post(
        "/auth/register",
        json=registration_payload("DUPLICATE@example.com"),
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"password": "short"},
    ],
    ids=["invalid-email", "short-password"],
)
def test_registration_rejects_invalid_email_and_short_password(
    client,
    overrides,
):
    payload = registration_payload("valid@example.com")
    payload.update(overrides)

    response = client.post("/auth/register", json=payload)

    assert response.status_code == 422


@pytest.mark.parametrize("timezone_name", ["UTC", "Asia/Kolkata"])
def test_registration_accepts_valid_iana_timezones(client, timezone_name):
    email = f"timezone-{timezone_name.replace('/', '-')}@example.com"
    response = client.post(
        "/auth/register",
        json={
            **registration_payload(email),
            "timezone": timezone_name,
        },
    )

    assert response.status_code == 201
    assert response.json()["timezone"] == timezone_name


@pytest.mark.parametrize("timezone_name", ["Invalid/Timezone", ""])
def test_registration_rejects_invalid_or_blank_iana_timezone(
    client,
    timezone_name,
):
    email = f"invalid-timezone-{len(timezone_name)}@example.com"
    response = client.post(
        "/auth/register",
        json={
            **registration_payload(email),
            "timezone": timezone_name,
        },
    )

    assert response.status_code == 422


def test_login_returns_bearer_access_token_for_correct_credentials(client):
    register_user(client, "login@example.com")

    response = login_user(client, "login@example.com")

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_rejects_incorrect_password(client):
    register_user(client, "wrong-password@example.com")

    response = login_user(
        client,
        "wrong-password@example.com",
        password="Incorrect-Password-1",
    )

    assert response.status_code == 401


def test_login_rejects_unknown_email(client):
    response = login_user(client, "unknown@example.com")

    assert response.status_code == 401


def test_valid_jwt_allows_auth_me_without_exposing_password_hash(client):
    user = register_user(client, "current-user@example.com")
    login_response = login_user(client, "current-user@example.com")
    access_token = login_response.json()["access_token"]

    response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == user["id"]
    assert response.json()["email"] == "current-user@example.com"
    assert "password_hash" not in response.json()


def test_auth_me_rejects_missing_token(client):
    response = client.get("/auth/me")

    assert response.status_code == 401


def test_auth_me_rejects_invalid_token(client):
    response = client.get(
        "/auth/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )

    assert response.status_code == 401


def test_auth_me_rejects_expired_token(client):
    expired_token = jwt.encode(
        {
            "sub": "1",
            "exp": datetime.now(timezone.utc) - timedelta(seconds=1),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401


def test_users_cannot_retrieve_each_others_records_or_list_them(
    client,
    test_database,
):
    user_a = register_user(client, "user-a@example.com")
    user_b = register_user(client, "user-b@example.com")
    login_response = login_user(client, "user-a@example.com")
    user_a_token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {user_a_token}"}

    now = datetime.now(timezone.utc)
    with test_database() as db:
        records = {
            "task_a": Task(user_id=user_a["id"], title="A task"),
            "task_b": Task(user_id=user_b["id"], title="B task"),
            "event_a": Event(
                user_id=user_a["id"],
                title="A event",
                starts_at=now,
            ),
            "event_b": Event(
                user_id=user_b["id"],
                title="B event",
                starts_at=now,
            ),
            "reminder_a": Reminder(
                user_id=user_a["id"],
                title="A reminder",
                remind_at=now,
            ),
            "reminder_b": Reminder(
                user_id=user_b["id"],
                title="B reminder",
                remind_at=now,
            ),
            "context_a": ContextItem(
                user_id=user_a["id"],
                context_type="preference",
                title="A context",
                value="A value",
            ),
            "context_b": ContextItem(
                user_id=user_b["id"],
                context_type="preference",
                title="B context",
                value="B value",
            ),
        }
        db.add_all(records.values())
        db.flush()
        record_ids = {
            name: record.id
            for name, record in records.items()
        }
        db.commit()

    other_user_endpoints = [
        f"/tasks/{record_ids['task_b']}",
        f"/events/{record_ids['event_b']}",
        f"/reminders/{record_ids['reminder_b']}",
        f"/context/{record_ids['context_b']}",
    ]
    for endpoint in other_user_endpoints:
        response = client.get(endpoint, headers=headers)
        assert response.status_code == 404

    user_owned_lists = [
        ("/tasks/", record_ids["task_a"], record_ids["task_b"]),
        ("/events/", record_ids["event_a"], record_ids["event_b"]),
        ("/reminders/", record_ids["reminder_a"], record_ids["reminder_b"]),
        ("/context/", record_ids["context_a"], record_ids["context_b"]),
    ]
    for endpoint, own_id, other_id in user_owned_lists:
        response = client.get(endpoint, headers=headers)
        assert response.status_code == 200
        returned_ids = {item["id"] for item in response.json()}
        assert own_id in returned_ids
        assert other_id not in returned_ids


def test_users_cannot_modify_or_delete_another_users_records(
    client,
    test_database,
):
    user_a = register_user(client, "modify-user-a@example.com")
    user_b = register_user(client, "modify-user-b@example.com")
    login_response = login_user(client, "modify-user-a@example.com")
    headers = {
        "Authorization": f"Bearer {login_response.json()['access_token']}"
    }

    now = datetime.now(timezone.utc)
    with test_database() as db:
        records = {
            "task_a": Task(user_id=user_a["id"], title="A task"),
            "task_b": Task(user_id=user_b["id"], title="B task"),
            "event_a": Event(
                user_id=user_a["id"],
                title="A event",
                starts_at=now,
            ),
            "event_b": Event(
                user_id=user_b["id"],
                title="B event",
                starts_at=now,
            ),
            "reminder_a": Reminder(
                user_id=user_a["id"],
                title="A reminder",
                remind_at=now,
            ),
            "reminder_b": Reminder(
                user_id=user_b["id"],
                title="B reminder",
                remind_at=now,
            ),
            "context_a": ContextItem(
                user_id=user_a["id"],
                context_type="preference",
                title="A context",
                value="A value",
            ),
            "context_b": ContextItem(
                user_id=user_b["id"],
                context_type="preference",
                title="B context",
                value="B value",
            ),
        }
        db.add_all(records.values())
        db.flush()
        record_ids = {
            name: record.id
            for name, record in records.items()
        }
        db.commit()

    protected_records = [
        ("/tasks", record_ids["task_b"], "B task", Task),
        ("/events", record_ids["event_b"], "B event", Event),
        ("/reminders", record_ids["reminder_b"], "B reminder", Reminder),
        ("/context", record_ids["context_b"], "B context", ContextItem),
    ]

    for collection_path, record_id, original_title, _model in protected_records:
        response = client.patch(
            f"{collection_path}/{record_id}",
            headers=headers,
            json={"title": "Changed by User A"},
        )
        assert response.status_code == 404

        response = client.delete(
            f"{collection_path}/{record_id}",
            headers=headers,
        )
        assert response.status_code == 404

    with test_database() as db:
        for _collection_path, record_id, original_title, model in protected_records:
            record = db.query(model).filter(model.id == record_id).one()
            assert record.user_id == user_b["id"]
            assert record.title == original_title


def test_context_links_are_isolated_between_users(client, test_database):
    user_a = register_user(client, "links-user-a@example.com")
    user_b = register_user(client, "links-user-b@example.com")
    user_a_login = login_user(client, "links-user-a@example.com")
    user_b_login = login_user(client, "links-user-b@example.com")
    user_a_headers = {
        "Authorization": f"Bearer {user_a_login.json()['access_token']}"
    }
    user_b_headers = {
        "Authorization": f"Bearer {user_b_login.json()['access_token']}"
    }

    now = datetime.now(timezone.utc)
    with test_database() as db:
        records = {
            "task_a": Task(user_id=user_a["id"], title="A task"),
            "task_b": Task(user_id=user_b["id"], title="B task"),
            "event_a": Event(
                user_id=user_a["id"],
                title="A event",
                starts_at=now,
            ),
            "event_b": Event(
                user_id=user_b["id"],
                title="B event",
                starts_at=now,
            ),
            "reminder_a": Reminder(
                user_id=user_a["id"],
                title="A reminder",
                remind_at=now,
            ),
            "reminder_b": Reminder(
                user_id=user_b["id"],
                title="B reminder",
                remind_at=now,
            ),
            "context_b": ContextItem(
                user_id=user_b["id"],
                context_type="preference",
                title="B context",
                value="B value",
            ),
        }
        db.add_all(records.values())
        db.flush()
        record_ids = {
            name: record.id
            for name, record in records.items()
        }
        db.commit()

    relationships = [
        (
            "task",
            record_ids["task_a"],
            record_ids["task_b"],
            f"/tasks/{{}}/context/{{}}",
            f"/tasks/{{}}/context",
        ),
        (
            "event",
            record_ids["event_a"],
            record_ids["event_b"],
            f"/events/{{}}/context/{{}}",
            f"/events/{{}}/context",
        ),
        (
            "reminder",
            record_ids["reminder_a"],
            record_ids["reminder_b"],
            f"/reminders/{{}}/context/{{}}",
            f"/reminders/{{}}/context",
        ),
    ]
    context_id = record_ids["context_b"]

    for _resource, own_parent_id, other_parent_id, link_path, list_path in relationships:
        other_link = link_path.format(other_parent_id, context_id)
        own_link = link_path.format(own_parent_id, context_id)
        other_associations = list_path.format(other_parent_id)
        own_associations = list_path.format(own_parent_id)

        response = client.post(other_link, headers=user_b_headers)
        assert response.status_code == 200
        assert response.json()["id"] == context_id

        response = client.get(other_associations, headers=user_b_headers)
        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == [context_id]

        for endpoint in (other_link, own_link):
            response = client.post(endpoint, headers=user_a_headers)
            assert response.status_code == 404

            response = client.delete(endpoint, headers=user_a_headers)
            assert response.status_code == 404

        response = client.get(other_associations, headers=user_a_headers)
        assert response.status_code == 404

        response = client.get(own_associations, headers=user_a_headers)
        assert response.status_code == 200
        assert response.json() == []

        response = client.get(other_associations, headers=user_b_headers)
        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == [context_id]

    with test_database() as db:
        assert db.query(TaskContext).count() == 1
        assert db.query(EventContext).count() == 1
        assert db.query(ReminderContext).count() == 1
