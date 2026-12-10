from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.task_scheduling import UrgencyCategory
from app.schemas.types import UTCResponseDateTime


AllocationReasonCode = Literal[
    "duration_unknown",
    "insufficient_contiguous_time",
    "unresolved_dependencies",
]


class ScheduledTaskAllocation(BaseModel):
    id: int
    title: str
    status: str
    priority: str
    urgency_category: UrgencyCategory
    starts_at: UTCResponseDateTime
    ends_at: UTCResponseDateTime
    duration_minutes: int
    explanation: str


class UnscheduledTaskAllocation(BaseModel):
    id: int
    title: str
    duration_minutes: int | None
    reason_code: AllocationReasonCode
    explanation: str
    unresolved_prerequisite_ids: list[int]


class TaskAllocationResponse(BaseModel):
    schedule_date: date
    timezone: str
    generated_at: UTCResponseDateTime
    scheduled_tasks: list[ScheduledTaskAllocation]
    unscheduled_tasks: list[UnscheduledTaskAllocation]

    model_config = ConfigDict(from_attributes=True)
