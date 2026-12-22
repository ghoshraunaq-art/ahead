
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models.reminder import Reminder
from app.models.reminder_delivery import ReminderDelivery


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


def register_and_authenticate(client):
    email = "reminder-api@example.com"
    password = "Correct-Horse-Battery-1"

    registration = client.post(
        "/auth/register",
        json={
            "name": "Reminder Test User",
            "email": email,
            "password": password,
            "timezone": "UTC",
        },
    )
    assert registration.status_code == 201

    login = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )
    assert login.status_code == 200

    return {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }


def create_queued_reminder(client, test_database, headers):
    response = client.post(
        "/reminders/",
        headers=headers,
        json={
            "title": "Test reminder",
            "message": "Reminder API lifecycle test",
            "remind_at": (
                datetime.now(timezone.utc) + timedelta(minutes=5)
            ).isoformat(),
        },
    )
    assert response.status_code == 200, response.text

    reminder_id = response.json()["id"]

    with test_database() as db:
        reminder = db.get(Reminder, reminder_id)
        reminder.status = "queued"

        delivery = ReminderDelivery(
            reminder_id=reminder_id,
            attempt_number=1,
            channel="in_app",
            status="queued",
            claim_token="test-claim-token",
            attempted_at=datetime.now(timezone.utc),
            finished_at=datetime.now(timezone.utc),
        )
        db.add(delivery)
        db.commit()
        delivery_id = delivery.id

    return reminder_id, delivery_id


@pytest.mark.parametrize(
    ("method", "path", "payload", "expected_status", "reason"),
    [
        (
            "post",
            "/{id}/snooze",
            {"minutes": 10},
            "pending",
            "SUPERSEDED_BY_SNOOZE",
        ),
        (
            "patch",
            "/{id}",
            {"title": "Updated reminder"},
            "pending",
            "SUPERSEDED_BY_EDIT",
        ),
        (
            "post",
            "/{id}/complete",
            None,
            "completed",
            "SUPERSEDED_BY_COMPLETED",
        ),
        (
            "post",
            "/{id}/dismiss",
            None,
            "dismissed",
            "SUPERSEDED_BY_DISMISSED",
        ),
        (
            "post",
            "/{id}/archive",
            None,
            "archived",
            "SUPERSEDED_BY_ARCHIVE",
        ),
    ],
)
def test_user_actions_supersede_queued_delivery_and_block_acknowledgement(
    client,
    test_database,
    method,
    path,
    payload,
    expected_status,
    reason,
):
    headers = register_and_authenticate(client)

    reminder_id, delivery_id = create_queued_reminder(
        client,
        test_database,
        headers,
    )

    response = getattr(client, method)(
        f"/reminders{path.format(id=reminder_id)}",
        headers=headers,
        json=payload,
    ) if payload is not None else getattr(client, method)(
        f"/reminders{path.format(id=reminder_id)}",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == expected_status

    with test_database() as db:
        reminder = db.get(Reminder, reminder_id)
        delivery = db.get(ReminderDelivery, delivery_id)

        assert reminder.status == expected_status
        assert delivery.status == "failed"
        assert delivery.error_code == reason
        assert delivery.finished_at is not None

    inbox = client.get(
        "/reminders/inbox",
        headers=headers,
    )
    assert inbox.status_code == 200
    assert all(
        item["id"] != delivery_id
        for item in inbox.json()
    )

    acknowledgement = client.post(
        f"/reminders/inbox/{delivery_id}/acknowledge",
        headers=headers,
    )

    assert acknowledgement.status_code == 409


def test_queued_delivery_can_be_acknowledged_once(
    client,
    test_database,
):
    headers = register_and_authenticate(client)

    reminder_id, delivery_id = create_queued_reminder(
        client,
        test_database,
        headers,
    )

    response = client.post(
        f"/reminders/inbox/{delivery_id}/acknowledge",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "acknowledged"

    with test_database() as db:
        reminder = db.get(Reminder, reminder_id)
        delivery = db.get(ReminderDelivery, delivery_id)

        assert reminder.status == "delivered"
        assert reminder.delivered_at is not None
        assert delivery.status == "acknowledged"
        assert delivery.finished_at is not None

    # Repeated acknowledgement is idempotent.
    repeated = client.post(
        f"/reminders/inbox/{delivery_id}/acknowledge",
        headers=headers,
    )

    assert repeated.status_code == 200
    assert repeated.json()["status"] == "acknowledged"
