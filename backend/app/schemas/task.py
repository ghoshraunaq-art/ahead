from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.time import normalize_optional_aware_datetime
from app.schemas.types import UTCResponseDateTime


TaskStatus = Literal[
    "pending",
    "in_progress",
    "completed",
    "cancelled",
]

TaskPriority = Literal[
    "low",
    "normal",
    "high",
]


class TaskCreate(BaseModel):
    title: str = Field(
        min_length=1,
        max_length=200,
    )
    description: str | None = None
    status: TaskStatus = "pending"
    priority: TaskPriority = "normal"
    due_at: datetime | None = None
    estimated_duration_minutes: int | None = Field(
        default=None,
        strict=True,
        gt=0,
    )
    category_id: int | None = Field(default=None, gt=0)

    @field_validator("due_at")
    @classmethod
    def normalize_due_at(cls, value: datetime | None) -> datetime | None:
        return normalize_optional_aware_datetime(value, field_name="due_at")

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Title cannot be empty")

        return value


class TaskUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    description: str | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_at: datetime | None = None
    estimated_duration_minutes: int | None = Field(
        default=None,
        strict=True,
        gt=0,
    )
    category_id: int | None = Field(default=None, gt=0)
    cancellation_reason: str | None = Field(default=None, max_length=1000)
    reschedule_reason: str | None = Field(default=None, max_length=1000)

    @field_validator("due_at")
    @classmethod
    def normalize_due_at(cls, value: datetime | None) -> datetime | None:
        return normalize_optional_aware_datetime(value, field_name="due_at")

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("Title cannot be empty")

        return value


class TaskResponse(BaseModel):
    id: int
    user_id: int
    title: str
    description: str | None
    status: str
    priority: str
    due_at: UTCResponseDateTime | None
    estimated_duration_minutes: int | None
    created_at: UTCResponseDateTime
    category_id: int | None = None
    original_due_at: UTCResponseDateTime | None = None
    completed_at: UTCResponseDateTime | None = None
    cancelled_at: UTCResponseDateTime | None = None
    cancellation_reason: str | None = None
    deleted_at: UTCResponseDateTime | None = None

    model_config = ConfigDict(from_attributes=True)
