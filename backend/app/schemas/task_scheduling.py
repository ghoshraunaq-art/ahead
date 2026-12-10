from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.types import UTCResponseDateTime


UrgencyCategory = Literal[
    "overdue",
    "due_soon",
    "goal_nearing",
    "later_deadline",
    "no_deadline",
]

SchedulingStatus = Literal[
    "blocked",
    "duration_unknown",
    "no_contiguous_interval",
    "ready",
]


class SchedulingGoalAssociation(BaseModel):
    id: int
    title: str
    status: str
    target_date: date | None


class UnmetPrerequisite(BaseModel):
    id: int
    title: str | None
    status: str


class TaskSchedulingResult(BaseModel):
    id: int
    title: str
    status: str
    priority: str
    urgency_category: UrgencyCategory
    blocked: bool
    unmet_prerequisites: list[UnmetPrerequisite]
    estimated_duration_minutes: int | None
    fits_available_time: bool | None
    suggested_starts_at: UTCResponseDateTime | None
    suggested_ends_at: UTCResponseDateTime | None
    scheduling_status: SchedulingStatus
    reason: str
    goal_associations: list[SchedulingGoalAssociation]


class TaskSchedulingResponse(BaseModel):
    schedule_date: date
    timezone: str
    generated_at: UTCResponseDateTime
    tasks: list[TaskSchedulingResult]

    model_config = ConfigDict(from_attributes=True)
