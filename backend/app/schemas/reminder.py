
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.time import normalize_aware_datetime
from app.schemas.types import UTCResponseDateTime


ReminderStatus = Literal[
    "pending",
    "triggered",
    "cancelled",
    "completed",
    "dismissed",
]


class ReminderCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    message: str | None = None
    remind_at: datetime
    status: Literal["pending", "cancelled"] = "pending"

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
        return normalize_aware_datetime(
            value,
            field_name="remind_at",
        )


class ReminderUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    message: str | None = None
    remind_at: datetime | None = None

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
    def normalize_remind_at(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is None:
            raise ValueError("remind_at cannot be null")

        return normalize_aware_datetime(
            value,
            field_name="remind_at",
        )


class ReminderSnooze(BaseModel):
    until: datetime | None = None
    minutes: int | None = Field(
        default=None,
        ge=1,
        le=10080,
    )

    @field_validator("until")
    @classmethod
    def normalize_until(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is None:
            return None

        return normalize_aware_datetime(
            value,
            field_name="until",
        )


class ReminderDeliveryResponse(BaseModel):
    id: int
    reminder_id: int
    attempt_number: int
    channel: str
    status: str
    attempted_at: UTCResponseDateTime
    finished_at: UTCResponseDateTime | None
    next_retry_at: UTCResponseDateTime | None
    error_code: str | None
    error_message: str | None

    model_config = ConfigDict(from_attributes=True)


class ReminderResponse(BaseModel):
    id: int
    user_id: int
    title: str
    message: str | None
    remind_at: UTCResponseDateTime
    status: str
    attempt_count: int = 0
    delivered_at: UTCResponseDateTime | None = None
    snoozed_until: UTCResponseDateTime | None = None
    archived_at: UTCResponseDateTime | None = None
    created_at: UTCResponseDateTime
    updated_at: UTCResponseDateTime | None = None

    model_config = ConfigDict(from_attributes=True)
