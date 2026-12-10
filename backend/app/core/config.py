import ipaddress
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEVELOPMENT_JWT_SECRET = "CHANGE_THIS_DEVELOPMENT_SECRET"
ApplicationEnvironment = Literal["development", "test", "staging", "production"]
JwtAlgorithm = Literal["HS256"]
MIN_JWT_SECRET_BYTES = 32


def _normalize_http_origin(value: str) -> str:
    if not value or value != value.strip() or any(char.isspace() for char in value):
        raise ValueError("CORS origins must be HTTP or HTTPS origins without whitespace")

    try:
        parsed = urlsplit(value)
        scheme = parsed.scheme.lower()
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"Invalid CORS origin: {value!r}") from exc

    if scheme not in {"http", "https"}:
        raise ValueError("CORS origins must use the http or https scheme")
    if not parsed.netloc or hostname is None:
        raise ValueError("CORS origins must include a hostname")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("CORS origins must not contain credentials")
    authority = value.split("://", 1)[1]
    if parsed.netloc.endswith(":"):
        raise ValueError("CORS origin ports must contain a valid port number")
    if parsed.path or parsed.query or parsed.fragment or any(
        delimiter in authority for delimiter in "/?#"
    ):
        raise ValueError("CORS entries must be origins without paths or suffixes")
    if "*" in parsed.netloc:
        raise ValueError("Wildcard CORS origins are not allowed")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("CORS origin ports must be between 1 and 65535")

    if ":" in hostname:
        if "%" in hostname:
            raise ValueError("Scoped IPv6 addresses are not valid CORS origins")
        try:
            normalized_host = f"[{ipaddress.IPv6Address(hostname).compressed}]"
        except ipaddress.AddressValueError as exc:
            raise ValueError(f"Invalid CORS origin hostname: {hostname!r}") from exc
    elif re.fullmatch(r"[0-9.]+", hostname):
        try:
            normalized_host = str(ipaddress.IPv4Address(hostname))
        except ipaddress.AddressValueError as exc:
            raise ValueError(f"Invalid CORS origin hostname: {hostname!r}") from exc
    else:
        try:
            normalized_host = hostname.encode("ascii").decode("ascii").lower()
        except UnicodeEncodeError as exc:
            raise ValueError(
                "Internationalized CORS hostnames must use explicit ASCII punycode"
            ) from exc
        labels = normalized_host.rstrip(".").split(".")
        if (
            len(normalized_host) > 253
            or not normalized_host.rstrip(".")
            or any(
                not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in labels
            )
        ):
            raise ValueError(f"Invalid CORS origin hostname: {hostname!r}")

    if port == (80 if scheme == "http" else 443):
        port = None
    authority = normalized_host if port is None else f"{normalized_host}:{port}"
    return f"{scheme}://{authority}"


def _parse_cors_origins(value: str) -> list[str]:
    if not value.strip():
        return []

    entries = [entry.strip() for entry in value.split(",")]
    if any(not entry for entry in entries):
        raise ValueError("CORS_ALLOWED_ORIGINS contains an empty origin")

    normalized = [_normalize_http_origin(entry) for entry in entries]
    return list(dict.fromkeys(normalized))


class Settings(BaseSettings):
    app_name: str = "Ahead API"
    environment: ApplicationEnvironment = Field(
        default="development",
        validation_alias="APP_ENV",
    )
    database_url: str

    jwt_secret_key: str = DEVELOPMENT_JWT_SECRET
    jwt_algorithm: JwtAlgorithm = "HS256"
    access_token_expire_minutes: int = Field(default=60, gt=0)
    cors_allowed_origins: str = Field(
        default="",
        validation_alias="CORS_ALLOWED_ORIGINS",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_jwt_secret(self) -> "Settings":
        configured_secret = self.jwt_secret_key.strip()
        if not configured_secret:
            raise ValueError("JWT_SECRET_KEY must not be blank")

        if (
            self.environment != "development"
            and configured_secret == DEVELOPMENT_JWT_SECRET
        ):
            raise ValueError(
                "JWT_SECRET_KEY must be configured outside development"
            )

        if self.environment != "development":
            normalized_secret = re.sub(r"[\s_]+", "-", configured_secret.casefold())
            placeholder_prefixes = (
                "change-this",
                "changeme",
                "replace-me",
                "your-secret",
                "your-key",
                "secret",
                "password",
                "default-secret",
                "example-secret",
                "placeholder",
            )
            if (
                len(configured_secret.encode("utf-8")) < MIN_JWT_SECRET_BYTES
                or len(set(configured_secret)) < 8
                or normalized_secret.startswith(placeholder_prefixes)
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be a non-placeholder secret of at least "
                    f"{MIN_JWT_SECRET_BYTES} bytes with at least 8 distinct "
                    "characters outside development"
                )

        origins = _parse_cors_origins(self.cors_allowed_origins)
        if self.environment in {"staging", "production"} and not origins:
            raise ValueError(
                "CORS_ALLOWED_ORIGINS must contain an explicit origin allowlist "
                "in staging and production"
            )

        return self

    @property
    def cors_origins(self) -> list[str]:
        return _parse_cors_origins(self.cors_allowed_origins)


settings = Settings()
