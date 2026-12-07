from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEVELOPMENT_JWT_SECRET = "CHANGE_THIS_DEVELOPMENT_SECRET"
ApplicationEnvironment = Literal["development", "test", "staging", "production"]


class Settings(BaseSettings):
    app_name: str = "Ahead API"
    environment: ApplicationEnvironment = Field(
        default="development",
        validation_alias="APP_ENV",
    )
    database_url: str

    jwt_secret_key: str = DEVELOPMENT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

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

        return self


settings = Settings()
