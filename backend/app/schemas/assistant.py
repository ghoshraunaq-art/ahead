from datetime import datetime, time
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.event import EventCreate, EventResponse
from app.schemas.task import TaskCreate, TaskPriority, TaskResponse
from app.schemas.types import UTCResponseDateTime
from app.schemas.routine import RoutineCreate, RoutineResponse


class AssistantIntakeRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=64)


class AssistantConversationResponse(BaseModel):
    conversation_id: str
    owner_id: int


class AssistantDraftItem(BaseModel):
    kind: Literal["task", "event", "routine"] = "task"
    title: str
    description: str | None = None
    priority: TaskPriority = "normal"
    due_at: UTCResponseDateTime | None = None
    starts_at: UTCResponseDateTime | None = None
    ends_at: UTCResponseDateTime | None = None
    recurrence: str | None = None
    clarification: str | None = None
    source: str = ""
    weekdays: list[int] | None = None
    start_time: time | None = None
    end_time: time | None = None
    timezone: str | None = None


class AssistantDraftResponse(BaseModel):
    conversation_id: str | None = None
    items: list[AssistantDraftItem]
    clarifications: list[str]
    requires_confirmation: bool


class AssistantDraftEditRequest(BaseModel):
    items: list[AssistantDraftItem] = Field(min_length=1, max_length=50)


class AssistantRoutineConfirm(RoutineCreate):
    """Validated routine fields accepted only at explicit confirmation."""


class AssistantConfirmRequest(BaseModel):
    confirmed: bool = False
    items: list[TaskCreate] = Field(default_factory=list, max_length=50)
    events: list[EventCreate] = Field(default_factory=list, max_length=50)
    routines: list[AssistantRoutineConfirm] = Field(default_factory=list, max_length=50)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def require_items(self):
        if not self.items and not self.events and not self.routines:
            raise ValueError("At least one task, event or routine is required")
        return self


class AssistantConfirmResponse(BaseModel):
    created_tasks: list[TaskResponse]
    created_events: list[EventResponse] = Field(default_factory=list)
    pending_routines: list[AssistantDraftItem] = Field(default_factory=list)
    created_routines: list[RoutineResponse] = Field(default_factory=list)
    confirmed: bool = True
