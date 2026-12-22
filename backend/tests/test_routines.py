import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.db.base import Base
from app.db.dependencies import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.user import User
from app.models.routine_occurrence import RoutineOccurrence


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        db.add_all([
            User(id=1, name="Routine User", email="routine@example.test", timezone="UTC"),
            User(id=2, name="Other User", email="other@example.test", timezone="UTC"),
        ])
        db.commit()

    previous = app.dependency_overrides.copy()

    def override_get_db():
        db = factory()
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
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def auth(user_id: int = 1):
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def test_routine_crud_and_activation(client):
    created = client.post(
        "/routines/",
        headers=auth(),
        json={
            "title": "Exercise",
            "weekdays": [1, 3, 5],
            "start_time": "18:00:00",
            "end_time": "19:00:00",
            "timezone": "Asia/Kolkata",
        },
    )
    assert created.status_code == 201
    routine = created.json()
    assert routine["weekdays"] == [1, 3, 5]
    assert routine["is_active"] is True

    updated = client.patch(
        f"/routines/{routine['id']}",
        headers=auth(),
        json={"is_active": False, "title": "Evening exercise"},
    )
    assert updated.status_code == 200
    assert updated.json()["is_active"] is False
    assert updated.json()["title"] == "Evening exercise"

    listed = client.get("/routines/", headers=auth())
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == routine["id"]


def test_routine_validation_and_ownership(client):
    invalid = client.post(
        "/routines/",
        headers=auth(),
        json={"title": "Invalid", "weekdays": [7], "start_time": "09:00:00"},
    )
    assert invalid.status_code == 422

    created = client.post(
        "/routines/",
        headers=auth(),
        json={"title": "Study", "weekdays": [6], "start_time": "10:00:00"},
    )
    assert created.status_code == 201
    routine_id = created.json()["id"]
    assert client.get(f"/routines/{routine_id}", headers=auth(2)).status_code == 404
    assert client.patch(
        f"/routines/{routine_id}", headers=auth(2), json={"title": "Spoof"}
    ).status_code == 404



def test_editing_routine_definition_rebuilds_future_scheduled_occurrences(client):
    created = client.post(
        "/routines/",
        headers=auth(),
        json={
            "title": "Study",
            "weekdays": [1],
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "timezone": "UTC",
        },
    )
    routine_id = created.json()["id"]
    generated = client.post(
        "/routine-occurrences/generate",
        headers=auth(),
        json={"start_date": "2035-01-01", "end_date": "2035-01-07"},
    )
    assert generated.status_code == 200
    assert generated.json()[0]["starts_at"].startswith("2035-01-02T09:00:00")

    updated = client.patch(
        f"/routines/{routine_id}",
        headers=auth(),
        json={"start_time": "10:00:00", "end_time": "11:00:00"},
    )
    assert updated.status_code == 200

    listed = client.get(
        "/routine-occurrences/",
        headers=auth(),
        params={"start_date": "2035-01-01", "end_date": "2035-01-07"},
    )
    assert listed.status_code == 200
    assert listed.json() == []

    regenerated = client.post(
        "/routine-occurrences/generate",
        headers=auth(),
        json={"start_date": "2035-01-01", "end_date": "2035-01-07"},
    )
    assert regenerated.status_code == 200
    assert regenerated.json()[0]["starts_at"].startswith("2035-01-02T10:00:00")
