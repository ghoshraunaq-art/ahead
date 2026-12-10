from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.types import UTCResponseDateTime


GoalStatus = Literal[
    "not_started",
    "in_progress",
    "completed",
    "paused",
    "cancelled",
]


class GoalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    status: GoalStatus = "not_started"
    target_date: date | None = None
    progress: int = Field(default=0, strict=True, ge=0, le=100)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty")
        return value


class GoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: GoalStatus | None = None
    target_date: date | None = None
    progress: int | None = Field(default=None, strict=True, ge=0, le=100)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("Title cannot be null")
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty")
        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: GoalStatus | None) -> GoalStatus:
        if value is None:
            raise ValueError("Status cannot be null")
        return value

    @field_validator("progress")
    @classmethod
    def validate_progress(cls, value: int | None) -> int:
        if value is None:
            raise ValueError("Progress cannot be null")
        return value


class GoalResponse(BaseModel):
    id: int
    title: str
    description: str | None
    status: str
    target_date: date | None
    progress: int
    created_at: UTCResponseDateTime
    updated_at: UTCResponseDateTime

    model_config = ConfigDict(from_attributes=True)
