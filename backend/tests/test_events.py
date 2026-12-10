from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SQLAlchemySession, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models.event import Event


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


def register_and_login(client: TestClient, email: str) -> dict[str, str]:
    registered = client.post(
        "/auth/register",
        json={
            "name": "Event Test User",
            "email": email,
            "password": "Correct-Horse-Battery-1",
            "timezone": "UTC",
        },
    )
    assert registered.status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": email, "password": "Correct-Horse-Battery-1"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def create_event(
    client: TestClient,
    headers: dict[str, str],
    starts_at: datetime,
    ends_at: datetime | None,
) -> dict:
    response = client.post(
        "/events/",
        headers=headers,
        json={
            "title": "Patch interval test event",
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat() if ends_at is not None else None,
        },
    )
    assert response.status_code == 200
    return response.json()


def stored_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def test_event_patch_validates_merged_interval_and_preserves_omitted_fields(
    client,
):
    headers = register_and_login(client, "event-patch-valid@example.com")
    start = datetime(2035, 1, 1, 10, tzinfo=timezone.utc)
    end = datetime(2035, 1, 1, 12, tzinfo=timezone.utc)
    event = create_event(client, headers, start, end)
    event_url = f"/events/{event['id']}"

    start_only = client.patch(
        event_url,
        headers=headers,
        json={"starts_at": datetime(2035, 1, 1, 11, tzinfo=timezone.utc).isoformat()},
    )
    assert start_only.status_code == 200
    assert datetime.fromisoformat(
        start_only.json()["starts_at"]
    ).utcoffset() == timezone.utc.utcoffset(None)
    assert datetime.fromisoformat(
        start_only.json()["ends_at"]
    ).utcoffset() == timezone.utc.utcoffset(None)
    assert stored_utc_datetime(
        datetime.fromisoformat(start_only.json()["starts_at"])
    ) == datetime(2035, 1, 1, 11, tzinfo=timezone.utc)
    assert stored_utc_datetime(
        datetime.fromisoformat(start_only.json()["ends_at"])
    ) == end

    end_only = client.patch(
        event_url,
        headers=headers,
        json={"ends_at": datetime(2035, 1, 1, 13, tzinfo=timezone.utc).isoformat()},
    )
    assert end_only.status_code == 200
    assert stored_utc_datetime(
        datetime.fromisoformat(end_only.json()["starts_at"])
    ) == datetime(2035, 1, 1, 11, tzinfo=timezone.utc)
    assert stored_utc_datetime(
        datetime.fromisoformat(end_only.json()["ends_at"])
    ) == datetime(2035, 1, 1, 13, tzinfo=timezone.utc)

    both = client.patch(
        event_url,
        headers=headers,
        json={
            "starts_at": datetime(2035, 1, 1, 14, tzinfo=timezone.utc).isoformat(),
            "ends_at": datetime(2035, 1, 1, 15, tzinfo=timezone.utc).isoformat(),
        },
    )
    assert both.status_code == 200

    omitted = client.patch(
        event_url,
        headers=headers,
        json={"title": "Renamed event"},
    )
    assert omitted.status_code == 200
    assert stored_utc_datetime(
        datetime.fromisoformat(omitted.json()["starts_at"])
    ) == datetime(2035, 1, 1, 14, tzinfo=timezone.utc)
    assert stored_utc_datetime(
        datetime.fromisoformat(omitted.json()["ends_at"])
    ) == datetime(2035, 1, 1, 15, tzinfo=timezone.utc)

    point_event = client.patch(
        event_url,
        headers=headers,
        json={"ends_at": None},
    )
    assert point_event.status_code == 200
    assert point_event.json()["ends_at"] is None

    explicit_null_start = client.patch(
        event_url,
        headers=headers,
        json={"starts_at": None},
    )
    assert explicit_null_start.status_code == 422


@pytest.mark.parametrize(
    "update_data",
    [
        {"starts_at": "2035-01-01T13:00:00+00:00"},
        {"ends_at": "2035-01-01T09:00:00+00:00"},
        {
            "starts_at": "2035-01-01T14:00:00+00:00",
            "ends_at": "2035-01-01T14:00:00+00:00",
        },
    ],
    ids=["start-only-invalid", "end-only-invalid", "both-invalid"],
)
def test_event_patch_rejects_invalid_final_interval_without_persisting(
    client,
    test_database,
    update_data,
):
    headers = register_and_login(client, "event-patch-invalid@example.com")
    start = datetime(2035, 1, 1, 10, tzinfo=timezone.utc)
    end = datetime(2035, 1, 1, 12, tzinfo=timezone.utc)
    event = create_event(client, headers, start, end)

    response = client.patch(
        f"/events/{event['id']}",
        headers=headers,
        json=update_data,
    )

    assert response.status_code == 422
    with test_database() as db:
        persisted = db.query(Event).filter(Event.id == event["id"]).one()
        assert stored_utc_datetime(persisted.starts_at) == start
        assert stored_utc_datetime(persisted.ends_at) == end


@pytest.mark.parametrize(
    ("starts_at", "ends_at"),
    [
        ("2035-01-01T10:00:00+00:00", "2035-01-01T12:00:00+02:00"),
        ("2035-01-01T10:00:00+00:00", "2035-01-01T11:00:00+02:00"),
    ],
    ids=["same-instant-different-offset", "reversed-instant-different-offset"],
)
def test_event_patch_compares_actual_instants_across_offsets(
    client,
    test_database,
    starts_at,
    ends_at,
):
    headers = register_and_login(client, "event-patch-offset@example.com")
    original_start = datetime(2035, 1, 1, 8, tzinfo=timezone.utc)
    original_end = datetime(2035, 1, 1, 12, tzinfo=timezone.utc)
    event = create_event(client, headers, original_start, original_end)

    response = client.patch(
        f"/events/{event['id']}",
        headers=headers,
        json={"starts_at": starts_at, "ends_at": ends_at},
    )

    assert response.status_code == 422
    with test_database() as db:
        persisted = db.query(Event).filter(Event.id == event["id"]).one()
        assert stored_utc_datetime(persisted.starts_at) == original_start
        assert stored_utc_datetime(persisted.ends_at) == original_end


def test_event_patch_commit_failure_rolls_back_and_propagates(
    client,
    test_database,
    monkeypatch,
):
    headers = register_and_login(client, "event-patch-commit@example.com")
    start = datetime(2035, 1, 1, 10, tzinfo=timezone.utc)
    end = datetime(2035, 1, 1, 12, tzinfo=timezone.utc)
    event = create_event(client, headers, start, end)
    failure = IntegrityError(
        "Event update statement",
        {},
        Exception("controlled event update failure"),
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
        client.patch(
            f"/events/{event['id']}",
            headers=headers,
            json={"starts_at": "2035-01-01T11:00:00+00:00"},
        )

    assert raised.value is failure
    assert len(rollback_calls) == 1
    with test_database() as db:
        persisted = db.query(Event).filter(Event.id == event["id"]).one()
        assert stored_utc_datetime(persisted.starts_at) == start
        assert stored_utc_datetime(persisted.ends_at) == end
