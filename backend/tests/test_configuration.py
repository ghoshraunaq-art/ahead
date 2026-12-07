import pytest
from pydantic import ValidationError

from app.core.config import DEVELOPMENT_JWT_SECRET, Settings


_MISSING = object()


def make_settings(
    monkeypatch,
    *,
    app_env: str | None = None,
    jwt_secret=_MISSING,
) -> Settings:
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    for variable in (
        "APP_ENV",
        "ENVIRONMENT",
        "APP_NAME",
        "JWT_ALGORITHM",
        "ACCESS_TOKEN_EXPIRE_MINUTES",
    ):
        monkeypatch.delenv(variable, raising=False)
    if app_env is not None:
        monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    if jwt_secret is not _MISSING:
        monkeypatch.setenv("JWT_SECRET_KEY", jwt_secret)

    return Settings(_env_file=None)


def test_development_defaults_to_placeholder_secret(monkeypatch):
    settings = make_settings(monkeypatch)

    assert settings.environment == "development"
    assert settings.jwt_secret_key == DEVELOPMENT_JWT_SECRET


def test_development_accepts_custom_secret(monkeypatch):
    settings = make_settings(
        monkeypatch,
        app_env="development",
        jwt_secret="development-only-test-secret",
    )

    assert settings.jwt_secret_key == "development-only-test-secret"


def test_test_environment_rejects_missing_secret(monkeypatch):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make_settings(monkeypatch, app_env="test")


def test_test_environment_rejects_placeholder_secret(monkeypatch):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make_settings(
            monkeypatch,
            app_env="test",
            jwt_secret=DEVELOPMENT_JWT_SECRET,
        )


def test_staging_environment_rejects_placeholder_secret(monkeypatch):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make_settings(
            monkeypatch,
            app_env="staging",
            jwt_secret=DEVELOPMENT_JWT_SECRET,
        )


def test_production_rejects_missing_secret(monkeypatch):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make_settings(monkeypatch, app_env="production")


def test_production_rejects_placeholder_secret(monkeypatch):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make_settings(
            monkeypatch,
            app_env="production",
            jwt_secret=DEVELOPMENT_JWT_SECRET,
        )


def test_production_accepts_configured_secret(monkeypatch):
    settings = make_settings(
        monkeypatch,
        app_env="production",
        jwt_secret="production-test-secret-value",
    )

    assert settings.environment == "production"
    assert settings.jwt_secret_key == "production-test-secret-value"


def test_blank_secret_is_rejected(monkeypatch):
    with pytest.raises(ValidationError, match="must not be blank"):
        make_settings(monkeypatch, app_env="development", jwt_secret="   ")


def test_unsupported_app_env_is_rejected(monkeypatch):
    with pytest.raises(ValidationError, match="APP_ENV"):
        make_settings(monkeypatch, app_env="preview")
