from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.core.time import normalize_optional_aware_datetime
from app.schemas.types import UTCResponseDateTime


OccurrenceStatus = Literal["scheduled", "completed", "skipped", "cancelled"]
MAX_OCCURRENCE_RANGE_DAYS = 366


class OccurrenceRange(BaseModel):
    start_date: date
    end_date: date
    routine_id: int | None = None

    @model_validator(mode="after")
    def validate_range(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must not precede start_date")
        if (self.end_date - self.start_date).days + 1 > MAX_OCCURRENCE_RANGE_DAYS:
            raise ValueError(f"date range must not exceed {MAX_OCCURRENCE_RANGE_DAYS} days")
        return self


class RoutineOccurrenceUpdate(BaseModel):
    status: OccurrenceStatus | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None

    @field_validator("starts_at", "ends_at")
    @classmethod
    def normalize_instants(cls, value: datetime | None, info) -> datetime | None:
        return normalize_optional_aware_datetime(value, field_name=info.field_name)

    @model_validator(mode="after")
    def validate_payload(self):
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null")
        if "starts_at" in self.model_fields_set and self.starts_at is None:
            raise ValueError("starts_at cannot be null")
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        if (
            self.starts_at is not None
            and self.ends_at is not None
            and self.ends_at <= self.starts_at
        ):
            raise ValueError("ends_at must be later than starts_at")
        return self


class RoutineOccurrenceResponse(BaseModel):
    id: int
    user_id: int
    routine_id: int
    local_date: date
    starts_at: UTCResponseDateTime
    ends_at: UTCResponseDateTime | None
    status: OccurrenceStatus
    created_at: UTCResponseDateTime
    updated_at: UTCResponseDateTime
    model_config = ConfigDict(from_attributes=True)
