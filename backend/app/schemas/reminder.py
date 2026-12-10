from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.time import normalize_aware_datetime
from app.schemas.types import UTCResponseDateTime


ReminderStatus = Literal[
    "pending",
    "triggered",
    "cancelled",
]


class ReminderCreate(BaseModel):
    title: str = Field(
        min_length=1,
        max_length=200,
    )
    message: str | None = None
    remind_at: datetime
    status: ReminderStatus = "pending"

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Title cannot be empty")

        return value

    @field_validator("remind_at")
    @classmethod
    def normalize_remind_at(cls, value: datetime) -> datetime:
        return normalize_aware_datetime(value, field_name="remind_at")


class ReminderUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    message: str | None = None
    remind_at: datetime | None = None
    status: ReminderStatus | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("Title cannot be empty")

        return value

    @field_validator("remind_at")
    @classmethod
    def normalize_remind_at(cls, value: datetime | None) -> datetime:
        if value is None:
            raise ValueError("remind_at cannot be null")

        return normalize_aware_datetime(value, field_name="remind_at")


class ReminderResponse(BaseModel):
    id: int
    user_id: int
    title: str
    message: str | None
    remind_at: UTCResponseDateTime
    status: str
    created_at: UTCResponseDateTime

    model_config = ConfigDict(from_attributes=True)
