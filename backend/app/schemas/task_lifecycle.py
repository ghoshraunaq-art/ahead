from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.time import normalize_optional_aware_datetime
from app.schemas.types import UTCResponseDateTime


class TaskCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Category name cannot be empty")
        return value


class TaskCategoryUpdate(TaskCategoryCreate):
    pass


class TaskCategoryResponse(BaseModel):
    id: int
    user_id: int
    name: str
    created_at: UTCResponseDateTime
    model_config = ConfigDict(from_attributes=True)


class TaskRescheduleRequest(BaseModel):
    due_at: datetime | None
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("due_at")
    @classmethod
    def normalize_due_at(cls, value: datetime | None) -> datetime | None:
        return normalize_optional_aware_datetime(value, field_name="due_at")


class TaskLifecycleEventResponse(BaseModel):
    id: int
    task_id: int
    event_type: Literal["status_changed", "rescheduled", "deleted"]
    previous_status: str | None
    new_status: str | None
    previous_due_at: UTCResponseDateTime | None
    new_due_at: UTCResponseDateTime | None
    reason: str | None
    occurred_at: UTCResponseDateTime
    model_config = ConfigDict(from_attributes=True)


class TaskProgressBucket(BaseModel):
    period_start: date
    created: int
    completed: int
    rescheduled: int


class TaskRescheduleInsight(BaseModel):
    task_id: int
    title: str
    reschedule_count: int


class TaskCategoryProgress(BaseModel):
    category_id: int | None
    category_name: str
    total: int
    pending: int
    in_progress: int
    completed: int
    cancelled: int
    overdue: int
    completion_percentage: float


class TaskAnalyticsResponse(BaseModel):
    timezone: str
    as_of: UTCResponseDateTime
    start_date: date
    end_date: date
    granularity: Literal["weekly", "monthly"]
    total_tasks_created: int
    active_tasks: int
    pending: int
    in_progress: int
    completed: int
    cancelled: int
    overdue: int
    deleted: int
    completion_percentage: float
    rescheduled_in_period: int
    frequently_rescheduled_tasks: list[TaskRescheduleInsight]
    categories: list[TaskCategoryProgress]
    history: list[TaskProgressBucket]
