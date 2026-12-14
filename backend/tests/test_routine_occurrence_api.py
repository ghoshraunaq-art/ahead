from datetime import date
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models.user import User


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        db.add_all([User(id=1, name="Routine User", email="occurrence@example.test", timezone="UTC"), User(id=2, name="Other", email="other-occurrence@example.test", timezone="UTC")])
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


def routine_payload():
    return {"title": "Exercise", "weekdays": [1], "start_time": "18:00:00", "timezone": "UTC"}


def test_generate_is_idempotent_and_status_is_user_owned(client):
    created = client.post("/routines/", headers=auth(), json=routine_payload())
    assert created.status_code == 201
    first = client.post(
        "/routine-occurrences/generate", headers=auth(),
        json={"start_date": "2035-01-01", "end_date": "2035-01-31"},
    )
    assert first.status_code == 200
    assert len(first.json()) == 5
    second = client.post(
        "/routine-occurrences/generate", headers=auth(),
        json={"start_date": "2035-01-01", "end_date": "2035-01-31"},
    )
    assert second.status_code == 200
    assert second.json() == []
    occurrence_id = first.json()[0]["id"]
    updated = client.patch(
        f"/routine-occurrences/{occurrence_id}", headers=auth(), json={"status": "completed"}
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "completed"
    assert client.patch(
        f"/routine-occurrences/{occurrence_id}", headers=auth(2), json={"status": "skipped"}
    ).status_code == 404


def test_occurrence_list_requires_valid_range(client):
    response = client.get(
        "/routine-occurrences/", headers=auth(),
        params={"start_date": "2035-02-01", "end_date": "2035-01-01"},
    )
    assert response.status_code == 422
