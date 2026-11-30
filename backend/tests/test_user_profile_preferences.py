from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, delete, event as sqlalchemy_event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models.user import User
from app.models.user_preferences import UserPreferences
from app.models.user_profile import UserProfile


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


def register_and_login(client: TestClient, email: str):
    registration = client.post(
        "/auth/register",
        json={
            "name": "Test User",
            "email": email,
            "password": "Correct-Horse-Battery-1",
            "timezone": "America/Los_Angeles",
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
        "user": registration.json(),
        "headers": {
            "Authorization": f"Bearer {login.json()['access_token']}"
        },
    }


def test_profile_can_be_created_retrieved_and_updated(client):
    account = register_and_login(client, "profile@example.com")
    headers = account["headers"]

    created = client.post(
        "/profile/",
        headers=headers,
        json={
            "about": "  I plan my weeks carefully. ",
            "occupation": "  Designer  ",
            "primary_goal": "Finish a personal project",
        },
    )

    assert created.status_code == 201
    assert created.json() == {
        "about": "I plan my weeks carefully.",
        "occupation": "Designer",
        "primary_goal": "Finish a personal project",
    }
    assert "user_id" not in created.json()
    assert "created_at" not in created.json()
    assert "updated_at" not in created.json()

    retrieved = client.get("/profile/", headers=headers)
    assert retrieved.status_code == 200
    assert retrieved.json() == created.json()

    updated = client.patch(
        "/profile/",
        headers=headers,
        json={"primary_goal": "Build a consistent routine"},
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "about": "I plan my weeks carefully.",
        "occupation": "Designer",
        "primary_goal": "Build a consistent routine",
    }

    duplicate = client.post("/profile/", headers=headers, json={})
    assert duplicate.status_code == 409


def test_profile_endpoints_report_missing_profile(client):
    account = register_and_login(client, "missing-profile@example.com")

    assert client.get("/profile/", headers=account["headers"]).status_code == 404
    assert (
        client.patch("/profile/", headers=account["headers"], json={}).status_code
        == 404
    )


def test_profile_patch_null_clears_field_and_omitted_fields_are_retained(client):
    account = register_and_login(client, "profile-patch-null@example.com")
    headers = account["headers"]

    created = client.post(
        "/profile/",
        headers=headers,
        json={
            "about": "Personal details",
            "occupation": "Engineer",
            "primary_goal": "Learn Spanish",
        },
    )
    assert created.status_code == 201

    updated = client.patch(
        "/profile/",
        headers=headers,
        json={"occupation": None},
    )

    assert updated.status_code == 200
    assert updated.json() == {
        "about": "Personal details",
        "occupation": None,
        "primary_goal": "Learn Spanish",
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"about": "   "},
        {"occupation": "x" * 121},
        {"primary_goal": "x" * 251},
    ],
    ids=["blank-about", "occupation-too-long", "goal-too-long"],
)
def test_profile_rejects_invalid_values(client, payload):
    account = register_and_login(client, "invalid-profile@example.com")

    response = client.post(
        "/profile/",
        headers=account["headers"],
        json=payload,
    )

    assert response.status_code == 422


def test_preferences_can_be_created_with_defaults_retrieved_and_updated(client):
    account = register_and_login(client, "preferences@example.com")
    headers = account["headers"]

    created = client.post("/preferences/", headers=headers, json={})

    assert created.status_code == 201
    assert created.json() == {
        "time_format": "24h",
        "week_start_day": "monday",
        "preferred_locale": "en-US",
        "default_reminder_lead_time_minutes": 15,
        "notifications_enabled": True,
    }
    assert "user_id" not in created.json()
    assert "timezone" not in created.json()
    assert "created_at" not in created.json()

    retrieved = client.get("/preferences/", headers=headers)
    assert retrieved.status_code == 200
    assert retrieved.json() == created.json()

    updated = client.patch(
        "/preferences/",
        headers=headers,
        json={
            "time_format": "12h",
            "week_start_day": "sunday",
            "preferred_locale": "fr-CA",
            "default_reminder_lead_time_minutes": 60,
            "notifications_enabled": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json() == {
        "time_format": "12h",
        "week_start_day": "sunday",
        "preferred_locale": "fr-CA",
        "default_reminder_lead_time_minutes": 60,
        "notifications_enabled": False,
    }

    duplicate = client.post("/preferences/", headers=headers, json={})
    assert duplicate.status_code == 409


def test_preferences_endpoints_report_missing_preferences(client):
    account = register_and_login(client, "missing-preferences@example.com")

    assert (
        client.get("/preferences/", headers=account["headers"]).status_code
        == 404
    )
    assert (
        client.patch(
            "/preferences/",
            headers=account["headers"],
            json={},
        ).status_code
        == 404
    )


def test_preferences_patch_null_is_rejected(client):
    account = register_and_login(client, "preferences-patch-null@example.com")
    headers = account["headers"]

    created = client.post(
        "/preferences/",
        headers=headers,
        json={"time_format": "12h", "week_start_day": "sunday"},
    )
    assert created.status_code == 201

    response = client.patch(
        "/preferences/",
        headers=headers,
        json={"time_format": None},
    )

    assert response.status_code == 422
    retrieved = client.get("/preferences/", headers=headers)
    assert retrieved.status_code == 200
    assert retrieved.json() == created.json()


def test_preferences_patch_retains_omitted_values_without_resetting_defaults(
    client,
):
    account = register_and_login(client, "preferences-patch-omitted@example.com")
    headers = account["headers"]

    created = client.post(
        "/preferences/",
        headers=headers,
        json={
            "time_format": "12h",
            "week_start_day": "sunday",
            "preferred_locale": "fr-CA",
            "default_reminder_lead_time_minutes": 90,
            "notifications_enabled": False,
        },
    )
    assert created.status_code == 201

    updated = client.patch(
        "/preferences/",
        headers=headers,
        json={"preferred_locale": "de-DE"},
    )

    assert updated.status_code == 200
    assert updated.json() == {
        "time_format": "12h",
        "week_start_day": "sunday",
        "preferred_locale": "de-DE",
        "default_reminder_lead_time_minutes": 90,
        "notifications_enabled": False,
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("time_format", "12-hour"),
        ("week_start_day", "funday"),
        ("preferred_locale", "english_US"),
        ("default_reminder_lead_time_minutes", -1),
        ("default_reminder_lead_time_minutes", 10081),
        ("notifications_enabled", "sometimes"),
    ],
    ids=[
        "invalid-time-format",
        "invalid-week-start",
        "invalid-locale",
        "negative-lead-time",
        "lead-time-over-seven-days",
        "invalid-notification-value",
    ],
)
def test_preferences_reject_invalid_values(client, field, value):
    account = register_and_login(client, "invalid-preferences@example.com")
    created = client.post(
        "/preferences/",
        headers=account["headers"],
        json={},
    )
    assert created.status_code == 201

    response = client.patch(
        "/preferences/",
        headers=account["headers"],
        json={field: value},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("get", "/profile/", None),
        ("post", "/profile/", {}),
        ("patch", "/profile/", {}),
        ("get", "/preferences/", None),
        ("post", "/preferences/", {}),
        ("patch", "/preferences/", {}),
    ],
)
def test_profile_and_preferences_require_authentication(
    client,
    method,
    path,
    payload,
):
    response = client.request(method, path, json=payload)

    assert response.status_code == 401


def test_profile_and_preferences_are_isolated_per_authenticated_user(
    client,
    test_database,
):
    user_a = register_and_login(client, "isolation-a@example.com")
    user_b = register_and_login(client, "isolation-b@example.com")

    profile_a = client.post(
        "/profile/",
        headers=user_a["headers"],
        json={"about": "Private A profile"},
    )
    profile_b = client.post(
        "/profile/",
        headers=user_b["headers"],
        json={"about": "Private B profile"},
    )
    preferences_a = client.post(
        "/preferences/",
        headers=user_a["headers"],
        json={"preferred_locale": "en-GB"},
    )
    preferences_b = client.post(
        "/preferences/",
        headers=user_b["headers"],
        json={"preferred_locale": "de-DE"},
    )
    assert profile_a.status_code == profile_b.status_code == 201
    assert preferences_a.status_code == preferences_b.status_code == 201

    updated_a_profile = client.patch(
        "/profile/",
        headers=user_a["headers"],
        json={"about": "Updated private A profile"},
    )
    updated_a_preferences = client.patch(
        "/preferences/",
        headers=user_a["headers"],
        json={"preferred_locale": "en-AU"},
    )
    assert updated_a_profile.status_code == 200
    assert updated_a_preferences.status_code == 200

    profile_b_after = client.get("/profile/", headers=user_b["headers"])
    preferences_b_after = client.get(
        "/preferences/",
        headers=user_b["headers"],
    )
    assert profile_b_after.status_code == 200
    assert profile_b_after.json()["about"] == "Private B profile"
    assert preferences_b_after.status_code == 200
    assert preferences_b_after.json()["preferred_locale"] == "de-DE"

    with test_database() as db:
        stored_profile_a = (
            db.query(UserProfile)
            .filter(UserProfile.user_id == user_a["user"]["id"])
            .one()
        )
        stored_profile_b = (
            db.query(UserProfile)
            .filter(UserProfile.user_id == user_b["user"]["id"])
            .one()
        )
        stored_preferences_a = (
            db.query(UserPreferences)
            .filter(UserPreferences.user_id == user_a["user"]["id"])
            .one()
        )
        stored_preferences_b = (
            db.query(UserPreferences)
            .filter(UserPreferences.user_id == user_b["user"]["id"])
            .one()
        )

        assert stored_profile_a.about == "Updated private A profile"
        assert stored_profile_b.about == "Private B profile"
        assert stored_preferences_a.preferred_locale == "en-AU"
        assert stored_preferences_b.preferred_locale == "de-DE"


def test_database_cascades_user_deletion_to_profile_and_preferences(
    client,
    test_database,
):
    account = register_and_login(client, "cascade@example.com")
    headers = account["headers"]
    user_id = account["user"]["id"]

    profile = client.post(
        "/profile/",
        headers=headers,
        json={"about": "Will be deleted"},
    )
    preferences = client.post(
        "/preferences/",
        headers=headers,
        json={},
    )
    assert profile.status_code == 201
    assert preferences.status_code == 201

    with test_database() as db:
        assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
        assert (
            db.query(UserProfile)
            .filter(UserProfile.user_id == user_id)
            .count()
            == 1
        )
        assert (
            db.query(UserPreferences)
            .filter(UserPreferences.user_id == user_id)
            .count()
            == 1
        )

        result = db.execute(delete(User).where(User.id == user_id))
        assert result.rowcount == 1
        db.commit()

        assert (
            db.query(UserProfile)
            .filter(UserProfile.user_id == user_id)
            .count()
            == 0
        )
        assert (
            db.query(UserPreferences)
            .filter(UserPreferences.user_id == user_id)
            .count()
            == 0
        )
