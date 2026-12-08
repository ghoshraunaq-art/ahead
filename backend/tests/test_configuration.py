import pytest
from pydantic import ValidationError

from app.core.config import DEVELOPMENT_JWT_SECRET, Settings


_MISSING = object()


def make_settings(
    monkeypatch,
    *,
    app_env: str | None = None,
    jwt_secret=_MISSING,
    cors_origins=_MISSING,
) -> Settings:
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    for variable in (
        "APP_ENV",
        "ENVIRONMENT",
        "APP_NAME",
        "JWT_ALGORITHM",
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        "CORS_ALLOWED_ORIGINS",
    ):
        monkeypatch.delenv(variable, raising=False)
    if app_env is not None:
        monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    if jwt_secret is not _MISSING:
        monkeypatch.setenv("JWT_SECRET_KEY", jwt_secret)
    if cors_origins is not _MISSING:
        monkeypatch.setenv("CORS_ALLOWED_ORIGINS", cors_origins)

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
        cors_origins="https://web.example.test",
    )

    assert settings.environment == "production"
    assert settings.jwt_secret_key == "production-test-secret-value"


def test_blank_secret_is_rejected(monkeypatch):
    with pytest.raises(ValidationError, match="must not be blank"):
        make_settings(monkeypatch, app_env="development", jwt_secret="   ")


def test_unsupported_app_env_is_rejected(monkeypatch):
    with pytest.raises(ValidationError, match="APP_ENV"):
        make_settings(monkeypatch, app_env="preview")


@pytest.mark.parametrize("app_env", ["staging", "production"])
def test_deployment_environments_require_explicit_cors_origins(
    monkeypatch,
    app_env,
):
    with pytest.raises(ValidationError, match="CORS_ALLOWED_ORIGINS"):
        make_settings(
            monkeypatch,
            app_env=app_env,
            jwt_secret="configured-test-secret",
        )


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*.example.test",
        "ftp://web.example.test",
        "https://web.example.test/path",
        "https://web.example.test/",
        "https://web.example.test?query=1",
        "https://web.example.test#fragment",
        "https://web.example.test?",
        "https://web.example.test#",
        "https://web.example.test:invalid",
        "https://web.example.test:",
        "https://web.example.test:65536",
        "https://web.example.test:0",
        "https://user@web.example.test",
        "https://bad_host.example.test",
        "https://faß.de",
    ],
)
def test_invalid_cors_origins_are_rejected(monkeypatch, origin):
    with pytest.raises(ValidationError, match="CORS"):
        make_settings(monkeypatch, cors_origins=origin)


def test_development_accepts_explicit_localhost_http_origin(monkeypatch):
    settings = make_settings(
        monkeypatch,
        app_env="development",
        cors_origins="http://localhost:54321",
    )

    assert settings.cors_origins == ["http://localhost:54321"]


def test_ipv4_origin_is_accepted(monkeypatch):
    settings = make_settings(
        monkeypatch,
        cors_origins="http://192.0.2.10:8080",
    )

    assert settings.cors_origins == ["http://192.0.2.10:8080"]


def test_ipv6_origin_is_accepted_and_compressed(monkeypatch):
    settings = make_settings(
        monkeypatch,
        cors_origins="https://[2001:0db8:0000:0000:0000:0000:0000:0001]",
    )

    assert settings.cors_origins == ["https://[2001:db8::1]"]


def test_explicit_punycode_is_preserved_without_adding_ascii_lookalike(monkeypatch):
    settings = make_settings(
        monkeypatch,
        cors_origins="https://xn--fa-hia.de",
    )

    assert settings.cors_origins == ["https://xn--fa-hia.de"]
    assert "https://fass.de" not in settings.cors_origins


def test_cors_origins_are_normalized_and_deduplicated(monkeypatch):
    settings = make_settings(
        monkeypatch,
        app_env="production",
        jwt_secret="configured-test-secret",
        cors_origins="HTTPS://WEB.EXAMPLE.TEST:443,https://web.example.test",
    )

    assert settings.cors_origins == ["https://web.example.test"]
