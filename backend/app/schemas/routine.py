from datetime import date, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.types import UTCResponseDateTime


SUPPORTED_RECURRENCE_RULES = {
    "daily": "daily",
    "weekly": "weekly",
    "weekdays": "weekdays",
    "weekends": "weekends",
    "biweekly": "biweekly",
    "every_2_weeks": "biweekly",
    "monthly": "monthly",
    "recurring": "weekly",
}


def _normalize_recurrence_rule(value: str) -> str:
    cleaned = value.strip().casefold()
    canonical = SUPPORTED_RECURRENCE_RULES.get(cleaned)
    if canonical is None:
        raise ValueError(
            "recurrence_rule must be one of: daily, weekly, weekdays, weekends, biweekly, monthly"
        )
    return canonical


class RoutineFields(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    recurrence_rule: str = Field(default="weekly", min_length=1, max_length=100)
    weekdays: list[int] = Field(min_length=1, max_length=7)
    start_time: time
    end_time: time | None = None
    start_date: date | None = None
    end_date: date | None = None
    timezone: str = Field(default="UTC", min_length=1, max_length=64)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title cannot be empty")
        return value

    @field_validator("recurrence_rule")
    @classmethod
    def validate_recurrence_rule(cls, value: str) -> str:
        return _normalize_recurrence_rule(value)

    @field_validator("weekdays")
    @classmethod
    def validate_weekdays(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value) or any(day < 0 or day > 6 for day in value):
            raise ValueError("weekdays must contain unique values from 0 through 6")
        return sorted(value)

    @field_validator("start_time", "end_time")
    @classmethod
    def local_wall_clock_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("routine times must be local wall-clock times")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone must be a valid IANA timezone") from exc
        return value

    @model_validator(mode="after")
    def validate_range(self):
        if self.end_time is not None and self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not precede start_date")
        return self


class RoutineCreate(RoutineFields):
    pass


class RoutineUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    recurrence_rule: str | None = Field(default=None, min_length=1, max_length=100)
    weekdays: list[int] | None = Field(default=None, min_length=1, max_length=7)
    start_time: time | None = None
    end_time: time | None = None
    start_date: date | None = None
    end_date: date | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    is_active: bool | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("title cannot be empty")
        return value

    @field_validator("recurrence_rule")
    @classmethod
    def validate_recurrence_rule(cls, value: str | None) -> str | None:
        if value is None:
            return value
        return _normalize_recurrence_rule(value)

    @field_validator("weekdays")
    @classmethod
    def validate_weekdays(cls, value: list[int] | None) -> list[int] | None:
        if value is not None and (len(set(value)) != len(value) or any(day < 0 or day > 6 for day in value)):
            raise ValueError("weekdays must contain unique values from 0 through 6")
        return sorted(value) if value is not None else None

    @field_validator("start_time", "end_time")
    @classmethod
    def local_wall_clock_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("routine times must be local wall-clock times")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone must be a valid IANA timezone") from exc
        return value


class RoutineResponse(RoutineFields):
    id: int
    user_id: int
    is_active: bool
    created_at: UTCResponseDateTime
    updated_at: UTCResponseDateTime
    model_config = ConfigDict(from_attributes=True)
