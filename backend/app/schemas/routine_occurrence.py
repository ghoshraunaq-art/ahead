from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


OccurrenceStatus = Literal["scheduled", "completed", "skipped", "cancelled"]


class OccurrenceRange(BaseModel):
    start_date: date
    end_date: date


class RoutineOccurrenceUpdate(BaseModel):
    status: OccurrenceStatus


class RoutineOccurrenceResponse(BaseModel):
    id: int
    user_id: int
    routine_id: int
    local_date: date
    starts_at: datetime
    ends_at: datetime | None
    status: OccurrenceStatus
    model_config = ConfigDict(from_attributes=True)
