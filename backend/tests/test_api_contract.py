import logging
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import app.api.routes.intelligence as intelligence_routes
import app.api.routes.planning as planning_routes
import app.api.routes.recommendations as recommendation_routes
from app.core.config import settings
from app.main import create_app


_SENSITIVE_SENTINEL = "private-database-detail-do-not-return"


def test_openapi_describes_bearer_auth_and_public_registration():
    schema = create_app(settings).openapi()

    assert "bearer JWT" in schema["info"]["description"]
    assert schema["components"]["securitySchemes"]["HTTPBearer"] == {
        "type": "http",
        "scheme": "bearer",
    }
    assert schema["paths"]["/tasks/"]["get"]["security"] == [
        {"HTTPBearer": []}
    ]
    assert "security" not in schema["paths"]["/auth/register"]["post"]


def test_application_logs_startup_and_shutdown(caplog):
    caplog.set_level(logging.INFO, logger="ahead.api")

    with TestClient(create_app(settings)) as client:
        assert client.get("/").status_code == 200

    assert "Ahead API startup completed" in caplog.text
    assert "Ahead API shutdown completed" in caplog.text


def test_unhandled_errors_keep_generic_response_and_log_safe_context(caplog):
    application = create_app(settings)

    def fail_for_test():
        raise RuntimeError(_SENSITIVE_SENTINEL)

    application.add_api_route(
        "/test/unhandled-error",
        fail_for_test,
        methods=["GET"],
    )
    caplog.set_level(logging.ERROR, logger="ahead.api")

    with TestClient(application, raise_server_exceptions=False) as client:
        response = client.get("/test/unhandled-error")

    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert _SENSITIVE_SENTINEL not in response.text
    assert _SENSITIVE_SENTINEL not in caplog.text
    assert "RuntimeError" in caplog.text
    assert "test/unhandled-error" in caplog.text


@pytest.mark.parametrize(
    ("route", "service_name", "operation", "call_kwargs"),
    [
        (
            intelligence_routes,
            "build_goal_intelligence",
            "goal_intelligence",
            {"db": object(), "current_user": SimpleNamespace(id=12)},
        ),
        (
            planning_routes,
            "build_daily_planning",
            "daily_planning",
            {
                "plan_date": None,
                "db": object(),
                "current_user": SimpleNamespace(id=12, timezone="UTC"),
            },
        ),
        (
            recommendation_routes,
            "generate_recommendations",
            "recommendations",
            {"db": object(), "current_user": SimpleNamespace(id=12)},
        ),
    ],
)
def test_service_value_errors_do_not_leak_details(
    route,
    service_name,
    operation,
    call_kwargs,
    monkeypatch,
    caplog,
):
    def fail_for_test(**_kwargs):
        raise ValueError(_SENSITIVE_SENTINEL)

    monkeypatch.setattr(route, service_name, fail_for_test)
    caplog.set_level(logging.ERROR, logger="ahead.api")

    with pytest.raises(HTTPException) as exc_info:
        if route is intelligence_routes:
            route.get_goal_intelligence_endpoint(**call_kwargs)
        elif route is planning_routes:
            route.get_daily_overview(**call_kwargs)
        else:
            route.get_recommendations(**call_kwargs)

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Internal server error"
    assert _SENSITIVE_SENTINEL not in exc_info.value.detail
    assert _SENSITIVE_SENTINEL not in caplog.text
    assert operation in caplog.text
