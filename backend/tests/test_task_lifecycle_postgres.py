"""Opt-in PostgreSQL tests. Requires AHEAD_TEST_DATABASE_URL targeting ahead_test."""

import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.security import create_access_token
from app.db.dependencies import get_db
from app.main import app
from app.models.user import User


@pytest.fixture
def postgres_client():
    url = os.environ.get("AHEAD_TEST_DATABASE_URL")
    if not url:
        pytest.skip("AHEAD_TEST_DATABASE_URL is not configured")
    if make_url(url).database != "ahead_test":
        pytest.fail("PostgreSQL lifecycle tests require the isolated ahead_test database")
    if make_url(settings.database_url).database != "ahead_test":
        pytest.fail("DATABASE_URL must also target ahead_test for PostgreSQL lifecycle tests")

    engine = create_engine(url)
    connection = engine.connect()
    database_name = connection.execute(text("SELECT current_database()")).scalar_one()
    connection.commit()
    if database_name != "ahead_test":
        connection.close()
        engine.dispose()
        pytest.fail("Refusing to run PostgreSQL lifecycle tests outside ahead_test")
    outer = connection.begin()
    session_factory = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        join_transaction_mode="create_savepoint",
    )
    previous = app.dependency_overrides.copy()

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    marker = uuid4().hex
    user_id = -int(marker[:7], 16)
    user_email = f"lifecycle-{marker}@example.test"
    user = User(
        id=user_id,
        name="Lifecycle Integration",
        email=user_email,
        timezone="Asia/Kolkata",
    )
    session = session_factory()
    session.add(user)
    session.commit()
    session.close()
    try:
        with TestClient(app) as client:
            client.headers.update({"Authorization": f"Bearer {create_access_token(user_id)}"})
            client._lifecycle_test_marker = marker
            yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        outer.rollback()
        connection.close()
        with engine.connect() as verification:
            remaining = verification.execute(
                text("SELECT count(*) FROM users WHERE email LIKE :pattern"),
                {"pattern": f"%{marker}%"},
            ).scalar_one()
        if remaining:
            pytest.fail("PostgreSQL lifecycle test data was not rolled back")
        engine.dispose()


def test_postgres_category_task_history_and_analytics(postgres_client):
    client = postgres_client
    category = client.post("/tasks/categories", json={"name": "Integration"})
    assert category.status_code == 201
    category_id = category.json()["id"]
    assert [item["id"] for item in client.get("/tasks/categories").json()] == [category_id]
    assert client.post("/tasks/categories", json={"name": " integration "}).status_code == 409

    marker = client._lifecycle_test_marker
    registered = client.post(
        "/auth/register",
        json={
            "name": "Other Integration User",
            "email": f"other-{marker}@example.com",
            "password": "SecureIntegrationPass123!",
            "timezone": "Asia/Kolkata",
        },
    )
    assert registered.status_code == 201
    other_headers = {
        "Authorization": f"Bearer {create_access_token(registered.json()['id'])}",
    }
    assert client.get("/tasks/categories", headers=other_headers).json() == []
    assert client.post(
        "/tasks/", headers=other_headers,
        json={"title": "Foreign category", "category_id": category_id},
    ).status_code == 404

    due_at = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    task = client.post(
        "/tasks/",
        json={"title": "PostgreSQL task", "category_id": category_id, "due_at": due_at},
    )
    assert task.status_code == 200
    task_id = task.json()["id"]
    assert _instant(task.json()["original_due_at"]) == _instant(due_at)
    assert client.get(f"/tasks/{task_id}", headers=other_headers).status_code == 404
    assert client.patch(
        f"/tasks/{task_id}", headers=other_headers, json={"status": "completed"},
    ).status_code == 404
    assert client.delete(f"/tasks/{task_id}", headers=other_headers).status_code == 404
    assert client.get(f"/tasks/{task_id}/history", headers=other_headers).status_code == 404
    assert client.post(
        f"/tasks/{task_id}/reschedule", headers=other_headers,
        json={"due_at": (datetime.now(timezone.utc) + timedelta(days=4)).isoformat()},
    ).status_code == 404

    for offset in (2, 3):
        moved = client.post(
            f"/tasks/{task_id}/reschedule",
            json={
                "due_at": (datetime.now(timezone.utc) + timedelta(days=offset)).isoformat(),
                "reason": f"Integration reschedule {offset}",
            },
        )
        assert moved.status_code == 200
        assert _instant(moved.json()["original_due_at"]) == _instant(due_at)
    assert len(client.get("/tasks/").json()) == 1

    completed = client.patch(f"/tasks/{task_id}", json={"status": "completed"})
    assert completed.status_code == 200
    assert completed.json()["completed_at"] is not None

    cancelled = client.post(
        "/tasks/", json={"title": "Cancelled task", "category_id": category_id},
    )
    assert cancelled.status_code == 200
    cancelled_result = client.patch(
        f"/tasks/{cancelled.json()['id']}",
        json={"status": "cancelled", "cancellation_reason": "No longer needed"},
    )
    assert cancelled_result.status_code == 200
    assert cancelled_result.json()["cancelled_at"] is not None
    assert cancelled_result.json()["completed_at"] is None

    history = client.get(f"/tasks/{task_id}/history")
    assert history.status_code == 200
    assert [item["event_type"] for item in history.json()] == [
        "rescheduled", "rescheduled", "status_changed",
    ]
    assert client.delete(f"/tasks/{task_id}").status_code == 200
    retained_history = client.get(f"/tasks/{task_id}/history")
    assert retained_history.status_code == 200
    assert retained_history.json()[-1]["event_type"] == "deleted"

    analytics = client.get("/tasks/analytics?granularity=weekly")
    assert analytics.status_code == 200
    assert analytics.json()["total_tasks_created"] == 2
    assert analytics.json()["completed"] == 0
    assert analytics.json()["cancelled"] == 1
    assert analytics.json()["deleted"] == 1
    assert analytics.json()["completion_percentage"] == 0
    assert analytics.json()["categories"][0]["category_name"] == "Integration"
    assert analytics.json()["categories"][0]["cancelled"] == 1
    assert client.get("/tasks/analytics", headers=other_headers).json()["total_tasks_created"] == 0


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
