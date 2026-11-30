from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event as sqlalchemy_event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.models.context import ContextItem
from app.models.goal import Goal
from app.models.resource import Resource
from app.models.resource_goal_links import GoalContext, GoalTask, ResourceContext
from app.models.task import Task
from app.models.user import User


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


def create_account(client: TestClient, email: str) -> dict:
    registration = client.post(
        "/auth/register",
        json={
            "name": "Test User",
            "email": email,
            "password": "Correct-Horse-Battery-1",
            "timezone": "UTC",
        },
    )
    assert registration.status_code == 201

    login = client.post(
        "/auth/login",
        json={"email": email, "password": "Correct-Horse-Battery-1"},
    )
    assert login.status_code == 200

    return {
        "user": registration.json(),
        "headers": {
            "Authorization": f"Bearer {login.json()['access_token']}"
        },
    }


def create_resource(
    client: TestClient,
    headers: dict[str, str],
    **fields,
) -> dict:
    response = client.post(
        "/resources/",
        headers=headers,
        json={"title": "Test resource", **fields},
    )
    assert response.status_code == 201
    return response.json()


def create_goal(
    client: TestClient,
    headers: dict[str, str],
    **fields,
) -> dict:
    response = client.post(
        "/goals/",
        headers=headers,
        json={"title": "Test goal", **fields},
    )
    assert response.status_code == 201
    return response.json()


def create_context(
    client: TestClient,
    headers: dict[str, str],
    title: str,
) -> dict:
    response = client.post(
        "/context/",
        headers=headers,
        json={
            "context_type": "fact",
            "title": title,
            "value": f"{title} value",
        },
    )
    assert response.status_code == 200
    return response.json()


def create_task(client: TestClient, headers: dict[str, str]) -> dict:
    response = client.post(
        "/tasks/",
        headers=headers,
        json={"title": "Contributing task"},
    )
    assert response.status_code == 200
    return response.json()


def test_resource_crud_defaults_and_partial_update(client):
    account = create_account(client, "resource-crud@example.com")
    headers = account["headers"]

    created = create_resource(
        client,
        headers,
        title="  Project brief  ",
        uri="https://example.com/brief",
        content="Initial notes",
    )
    assert created["title"] == "Project brief"
    assert created["resource_type"] == "other"
    assert created["description"] is None
    assert created["uri"] == "https://example.com/brief"
    assert created["content"] == "Initial notes"
    assert "user_id" not in created

    listed = client.get("/resources/", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [created["id"]]

    retrieved = client.get(f"/resources/{created['id']}", headers=headers)
    assert retrieved.status_code == 200
    assert retrieved.json() == created

    updated = client.patch(
        f"/resources/{created['id']}",
        headers=headers,
        json={"description": "Updated summary", "uri": None},
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "Updated summary"
    assert updated.json()["uri"] is None
    assert updated.json()["content"] == "Initial notes"

    deleted = client.delete(f"/resources/{created['id']}", headers=headers)
    assert deleted.status_code == 200
    assert client.get(f"/resources/{created['id']}", headers=headers).status_code == 404
    assert client.get("/resources/", headers=headers).json() == []


def test_resource_validates_type_title_and_uri(client):
    account = create_account(client, "resource-validation@example.com")
    invalid_payloads = [
        {"title": "Invalid type", "resource_type": "image"},
        {"title": "   "},
        {"title": "Invalid URL", "uri": "not-a-url"},
        {"title": "Long URI", "uri": "https://example.com/" + "x" * 2050},
    ]

    for payload in invalid_payloads:
        response = client.post(
            "/resources/",
            headers=account["headers"],
            json=payload,
        )
        assert response.status_code == 422

    resource = create_resource(client, account["headers"])
    invalid_update = client.patch(
        f"/resources/{resource['id']}",
        headers=account["headers"],
        json={"resource_type": "image"},
    )
    assert invalid_update.status_code == 422


def test_goal_crud_defaults_and_partial_update(client):
    account = create_account(client, "goal-crud@example.com")
    headers = account["headers"]

    created = create_goal(client, headers, target_date="2027-06-15")
    assert created["status"] == "not_started"
    assert created["progress"] == 0
    assert created["target_date"] == "2027-06-15"
    assert "user_id" not in created

    listed = client.get("/goals/", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [created["id"]]

    retrieved = client.get(f"/goals/{created['id']}", headers=headers)
    assert retrieved.status_code == 200
    assert retrieved.json() == created

    updated = client.patch(
        f"/goals/{created['id']}",
        headers=headers,
        json={"status": "in_progress", "progress": 35},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "in_progress"
    assert updated.json()["progress"] == 35
    assert updated.json()["target_date"] == "2027-06-15"

    deleted = client.delete(f"/goals/{created['id']}", headers=headers)
    assert deleted.status_code == 200
    assert client.get(f"/goals/{created['id']}", headers=headers).status_code == 404
    assert client.get("/goals/", headers=headers).json() == []


def test_goal_patch_clears_nullable_fields_and_retains_omitted_fields(client):
    account = create_account(client, "goal-null-patch@example.com")
    headers = account["headers"]
    goal = create_goal(
        client,
        headers,
        description="Existing description",
        target_date="2027-06-15",
        status="in_progress",
        progress=40,
    )

    description_update = client.patch(
        f"/goals/{goal['id']}",
        headers=headers,
        json={"description": None},
    )
    assert description_update.status_code == 200
    assert description_update.json()["description"] is None
    assert description_update.json()["target_date"] == "2027-06-15"
    assert description_update.json()["status"] == "in_progress"
    assert description_update.json()["progress"] == 40

    target_date_update = client.patch(
        f"/goals/{goal['id']}",
        headers=headers,
        json={"target_date": None},
    )
    assert target_date_update.status_code == 200
    assert target_date_update.json()["description"] is None
    assert target_date_update.json()["target_date"] is None
    assert target_date_update.json()["status"] == "in_progress"
    assert target_date_update.json()["progress"] == 40


@pytest.mark.parametrize("field", ["title", "status", "progress"])
def test_goal_patch_rejects_null_for_required_fields(client, field):
    account = create_account(client, f"goal-null-{field}@example.com")
    headers = account["headers"]
    goal = create_goal(client, headers, title="Preserved goal", progress=20)

    response = client.patch(
        f"/goals/{goal['id']}",
        headers=headers,
        json={field: None},
    )

    assert response.status_code == 422
    current = client.get(f"/goals/{goal['id']}", headers=headers)
    assert current.status_code == 200
    assert current.json() == goal


def test_goal_validates_status_progress_title_and_target_date(client):
    account = create_account(client, "goal-validation@example.com")
    invalid_payloads = [
        {"title": "Invalid status", "status": "active"},
        {"title": "Negative progress", "progress": -1},
        {"title": "Excess progress", "progress": 101},
        {"title": "Fractional progress", "progress": 5.5},
        {"title": "Blank title", "title": "   "},
        {"title": "Invalid date", "target_date": "not-a-date"},
    ]

    for payload in invalid_payloads:
        response = client.post(
            "/goals/",
            headers=account["headers"],
            json=payload,
        )
        assert response.status_code == 422

    goal = create_goal(client, account["headers"])
    invalid_update = client.patch(
        f"/goals/{goal['id']}",
        headers=account["headers"],
        json={"progress": 101},
    )
    assert invalid_update.status_code == 422


def test_resource_and_goal_crud_require_authentication(client):
    requests = [
        ("post", "/resources/", {"title": "Resource"}),
        ("get", "/resources/", None),
        ("get", "/resources/1", None),
        ("patch", "/resources/1", {"title": "Updated"}),
        ("delete", "/resources/1", None),
        ("post", "/goals/", {"title": "Goal"}),
        ("get", "/goals/", None),
        ("get", "/goals/1", None),
        ("patch", "/goals/1", {"title": "Updated"}),
        ("delete", "/goals/1", None),
        ("post", "/resources/1/context/1", None),
        ("get", "/resources/1/context", None),
        ("delete", "/resources/1/context/1", None),
        ("post", "/goals/1/context/1", None),
        ("get", "/goals/1/context", None),
        ("delete", "/goals/1/context/1", None),
        ("post", "/goals/1/tasks/1", None),
        ("get", "/goals/1/tasks", None),
        ("delete", "/goals/1/tasks/1", None),
    ]

    for method, path, payload in requests:
        response = client.request(method, path, json=payload)
        assert response.status_code == 401, (method, path)


def test_resource_and_goal_crud_are_isolated_between_users(client):
    user_a = create_account(client, "domain-owner-a@example.com")
    user_b = create_account(client, "domain-owner-b@example.com")
    resource_a = create_resource(client, user_a["headers"], title="A resource")
    resource_b = create_resource(client, user_b["headers"], title="B resource")
    goal_a = create_goal(client, user_a["headers"], title="A goal")
    goal_b = create_goal(client, user_b["headers"], title="B goal")

    for path in (
        f"/resources/{resource_b['id']}",
        f"/goals/{goal_b['id']}",
    ):
        response = client.get(path, headers=user_a["headers"])
        assert response.status_code == 404

    for path in (
        f"/resources/{resource_b['id']}",
        f"/goals/{goal_b['id']}",
    ):
        response = client.patch(
            path,
            headers=user_a["headers"],
            json={"title": "Changed by A"},
        )
        assert response.status_code == 404

    for path in (
        f"/resources/{resource_b['id']}",
        f"/goals/{goal_b['id']}",
    ):
        response = client.delete(path, headers=user_a["headers"])
        assert response.status_code == 404

    assert [item["id"] for item in client.get("/resources/", headers=user_a["headers"]).json()] == [resource_a["id"]]
    assert [item["id"] for item in client.get("/goals/", headers=user_a["headers"]).json()] == [goal_a["id"]]
    assert client.get(f"/resources/{resource_b['id']}", headers=user_b["headers"]).json()["title"] == "B resource"
    assert client.get(f"/goals/{goal_b['id']}", headers=user_b["headers"]).json()["title"] == "B goal"


def test_resource_context_associations_validate_ownership_and_duplicates(client):
    user_a = create_account(client, "resource-links-a@example.com")
    user_b = create_account(client, "resource-links-b@example.com")
    resource_a = create_resource(client, user_a["headers"], title="A resource")
    resource_b = create_resource(client, user_b["headers"], title="B resource")
    context_a = create_context(client, user_a["headers"], "A context")
    context_b = create_context(client, user_b["headers"], "B context")

    own_link = f"/resources/{resource_a['id']}/context/{context_a['id']}"
    attached = client.post(own_link, headers=user_a["headers"])
    assert attached.status_code == 200
    assert attached.json()["id"] == context_a["id"]
    assert client.post(own_link, headers=user_a["headers"]).status_code == 409

    for path in (
        f"/resources/{resource_b['id']}/context/{context_b['id']}",
        f"/resources/{resource_a['id']}/context/{context_b['id']}",
    ):
        assert client.post(path, headers=user_a["headers"]).status_code == 404
        assert client.delete(path, headers=user_a["headers"]).status_code == 404

    assert (
        client.get(
            f"/resources/{resource_b['id']}/context",
            headers=user_a["headers"],
        ).status_code
        == 404
    )
    own_context = client.get(
        f"/resources/{resource_a['id']}/context",
        headers=user_a["headers"],
    )
    assert own_context.status_code == 200
    assert [item["id"] for item in own_context.json()] == [context_a["id"]]

    assert client.delete(own_link, headers=user_a["headers"]).status_code == 200
    assert client.delete(own_link, headers=user_a["headers"]).status_code == 404
    assert client.get(
        f"/resources/{resource_a['id']}/context",
        headers=user_a["headers"],
    ).json() == []


def test_goal_context_associations_validate_ownership_and_duplicates(client):
    user_a = create_account(client, "goal-context-a@example.com")
    user_b = create_account(client, "goal-context-b@example.com")
    goal_a = create_goal(client, user_a["headers"], title="A goal")
    goal_b = create_goal(client, user_b["headers"], title="B goal")
    context_a = create_context(client, user_a["headers"], "A context")
    context_b = create_context(client, user_b["headers"], "B context")

    own_link = f"/goals/{goal_a['id']}/context/{context_a['id']}"
    assert client.post(own_link, headers=user_a["headers"]).status_code == 200
    assert client.post(own_link, headers=user_a["headers"]).status_code == 409

    for path in (
        f"/goals/{goal_b['id']}/context/{context_b['id']}",
        f"/goals/{goal_a['id']}/context/{context_b['id']}",
    ):
        assert client.post(path, headers=user_a["headers"]).status_code == 404
        assert client.delete(path, headers=user_a["headers"]).status_code == 404

    assert (
        client.get(
            f"/goals/{goal_b['id']}/context",
            headers=user_a["headers"],
        ).status_code
        == 404
    )
    own_context = client.get(
        f"/goals/{goal_a['id']}/context",
        headers=user_a["headers"],
    )
    assert [item["id"] for item in own_context.json()] == [context_a["id"]]

    assert client.delete(own_link, headers=user_a["headers"]).status_code == 200
    assert client.get(
        f"/goals/{goal_a['id']}/context",
        headers=user_a["headers"],
    ).json() == []


def test_goal_task_associations_validate_ownership_and_duplicates(client):
    user_a = create_account(client, "goal-task-a@example.com")
    user_b = create_account(client, "goal-task-b@example.com")
    goal_a = create_goal(client, user_a["headers"], title="A goal")
    goal_b = create_goal(client, user_b["headers"], title="B goal")
    task_a = create_task(client, user_a["headers"])
    task_b = create_task(client, user_b["headers"])

    own_link = f"/goals/{goal_a['id']}/tasks/{task_a['id']}"
    attached = client.post(own_link, headers=user_a["headers"])
    assert attached.status_code == 200
    assert attached.json()["id"] == task_a["id"]
    assert client.post(own_link, headers=user_a["headers"]).status_code == 409

    for path in (
        f"/goals/{goal_b['id']}/tasks/{task_b['id']}",
        f"/goals/{goal_a['id']}/tasks/{task_b['id']}",
    ):
        assert client.post(path, headers=user_a["headers"]).status_code == 404
        assert client.delete(path, headers=user_a["headers"]).status_code == 404

    assert (
        client.get(
            f"/goals/{goal_b['id']}/tasks",
            headers=user_a["headers"],
        ).status_code
        == 404
    )
    own_tasks = client.get(
        f"/goals/{goal_a['id']}/tasks",
        headers=user_a["headers"],
    )
    assert own_tasks.status_code == 200
    assert [item["id"] for item in own_tasks.json()] == [task_a["id"]]

    assert client.delete(own_link, headers=user_a["headers"]).status_code == 200
    assert client.get(
        f"/goals/{goal_a['id']}/tasks",
        headers=user_a["headers"],
    ).json() == []


def test_resource_and_goal_delete_cascades_to_association_rows(
    client,
    test_database,
):
    account = create_account(client, "association-cascade@example.com")
    resource = create_resource(client, account["headers"])
    goal = create_goal(client, account["headers"])
    context = create_context(client, account["headers"], "Cascade context")
    task = create_task(client, account["headers"])

    assert (
        client.post(
            f"/resources/{resource['id']}/context/{context['id']}",
            headers=account["headers"],
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/goals/{goal['id']}/context/{context['id']}",
            headers=account["headers"],
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/goals/{goal['id']}/tasks/{task['id']}",
            headers=account["headers"],
        ).status_code
        == 200
    )

    with test_database() as db:
        assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
        db.execute(delete(Resource).where(Resource.id == resource["id"]))
        db.execute(delete(Goal).where(Goal.id == goal["id"]))
        db.commit()

        assert db.query(ResourceContext).count() == 0
        assert db.query(GoalContext).count() == 0
        assert db.query(GoalTask).count() == 0


def test_user_deletion_cascades_to_owned_resources_and_goals(
    client,
    test_database,
):
    account = create_account(client, "owner-cascade@example.com")
    resource = create_resource(client, account["headers"])
    goal = create_goal(client, account["headers"])
    user_id = account["user"]["id"]

    with test_database() as db:
        assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
        result = db.execute(delete(User).where(User.id == user_id))
        assert result.rowcount == 1
        db.commit()

        assert db.query(Resource).filter(Resource.id == resource["id"]).count() == 0
        assert db.query(Goal).filter(Goal.id == goal["id"]).count() == 0


def test_goal_resource_database_checks_reject_invalid_values(
    client,
    test_database,
):
    account = create_account(client, "database-checks@example.com")
    user_id = account["user"]["id"]

    with test_database() as db:
        assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1

        db.add(
            Goal(
                user_id=user_id,
                title="Invalid status",
                status="invalid_status",
                progress=0,
            )
        )
        with pytest.raises(IntegrityError, match="ck_goals_status"):
            db.commit()
        db.rollback()

        db.add(
            Goal(
                user_id=user_id,
                title="Invalid progress",
                status="not_started",
                progress=101,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        db.add(
            Resource(
                user_id=user_id,
                title="Invalid resource kind",
                resource_type="image",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
