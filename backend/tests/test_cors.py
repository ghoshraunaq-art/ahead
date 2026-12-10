import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def cors_settings(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("JWT_SECRET_KEY", "cors-test-secret-key-0000000000000000")
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "https://web.example.test,http://localhost:54321",
    )
    monkeypatch.setenv("APP_NAME", "Ahead CORS Test")
    return Settings(_env_file=None)


@pytest.fixture
def cors_client(cors_settings):
    with TestClient(create_app(cors_settings)) as client:
        yield client


def test_allowed_origin_can_read_normal_api_response(cors_client):
    response = cors_client.get(
        "/",
        headers={"Origin": "https://web.example.test"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == (
        "https://web.example.test"
    )
    assert "access-control-allow-credentials" not in response.headers


def test_disallowed_origin_receives_no_cors_permission(cors_client):
    response = cors_client.get(
        "/",
        headers={"Origin": "https://unlisted.example.test"},
    )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-credentials" not in response.headers


def test_preflight_allows_required_method_and_authorization_headers(cors_client):
    response = cors_client.options(
        "/tasks/",
        headers={
            "Origin": "https://web.example.test",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == (
        "https://web.example.test"
    )
    allowed_methods = {
        method.strip()
        for method in response.headers["access-control-allow-methods"].split(",")
    }
    assert allowed_methods == {"GET", "POST", "PATCH", "DELETE"}
    allowed_headers = {
        header.strip().lower()
        for header in response.headers["access-control-allow-headers"].split(",")
    }
    assert {"authorization", "content-type"} <= allowed_headers
    assert "access-control-allow-credentials" not in response.headers


def test_preflight_rejects_method_not_used_by_api(cors_client):
    response = cors_client.options(
        "/tasks/",
        headers={
            "Origin": "https://web.example.test",
            "Access-Control-Request-Method": "PUT",
        },
    )

    assert response.status_code == 400


def test_preflight_rejects_unlisted_request_header(cors_client):
    response = cors_client.options(
        "/tasks/",
        headers={
            "Origin": "https://web.example.test",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "x-requested-with",
        },
    )

    assert response.status_code == 400


def test_unhandled_server_errors_keep_cors_for_allowed_origins(cors_settings):
    application = create_app(cors_settings)

    def fail_for_test():
        raise RuntimeError("deliberate test failure")

    application.add_api_route("/_test/failure", fail_for_test, methods=["GET"])

    with TestClient(application, raise_server_exceptions=False) as client:
        allowed_response = client.get(
            "/_test/failure",
            headers={"Origin": "https://web.example.test"},
        )
        denied_response = client.get(
            "/_test/failure",
            headers={"Origin": "https://unlisted.example.test"},
        )

    assert allowed_response.status_code == 500
    assert allowed_response.headers["access-control-allow-origin"] == (
        "https://web.example.test"
    )
    assert "access-control-allow-credentials" not in allowed_response.headers
    assert denied_response.status_code == 500
    assert "access-control-allow-origin" not in denied_response.headers
    assert "access-control-allow-credentials" not in denied_response.headers


def test_factory_builds_independent_apps_without_duplicate_routes(cors_settings):
    first_app = create_app(cors_settings)
    second_app = create_app(cors_settings)

    def route_keys(application):
        return [
            (route.path, tuple(sorted(route.methods or ())))
            for route in application.routes
            if hasattr(route, "methods")
        ]

    assert first_app is not second_app
    assert isinstance(first_app, FastAPI)
    assert isinstance(second_app, FastAPI)
    assert len(route_keys(first_app)) == len(set(route_keys(first_app)))
    assert len(route_keys(second_app)) == len(set(route_keys(second_app)))
