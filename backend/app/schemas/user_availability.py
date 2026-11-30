from datetime import time

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class UserAvailabilityWindowCreate(BaseModel):
    weekday: int = Field(strict=True, ge=0, le=6)
    start_time: time
    end_time: time

    @field_validator("start_time", "end_time")
    @classmethod
    def require_local_wall_clock_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Availability times must be local wall-clock times")
        return value

    @model_validator(mode="after")
    def validate_time_range(self):
        if self.start_time >= self.end_time:
            raise ValueError("start_time must be earlier than end_time")
        return self


class UserAvailabilityWindowUpdate(BaseModel):
    weekday: int | None = Field(default=None, strict=True, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None

    @field_validator("weekday", "start_time", "end_time")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Availability window fields cannot be null")
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def require_local_wall_clock_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Availability times must be local wall-clock times")
        return value


class UserAvailabilityWindowResponse(BaseModel):
    id: int
    weekday: int
    start_time: time
    end_time: time

    model_config = ConfigDict(from_attributes=True)