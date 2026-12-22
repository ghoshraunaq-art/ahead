from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.goal_intelligence import GoalIntelligenceSummary
from app.schemas.planning import DailyPlanningResponse, PlannedEvent, PlannedTask
from app.schemas.recommendation import Recommendation
from app.schemas.task_allocation import (
    ScheduledTaskAllocation,
    TaskAllocationResponse,
    UnscheduledTaskAllocation,
)
from app.schemas.task_scheduling import TaskSchedulingResponse, TaskSchedulingResult
from app.schemas.types import UTCResponseDateTime


class DailyPlanningInterval(BaseModel):
    starts_at: UTCResponseDateTime
    ends_at: UTCResponseDateTime


class DailyPlanningTaskResult(BaseModel):
    task: PlannedTask
    scheduling: TaskSchedulingResult
    allocation: ScheduledTaskAllocation | UnscheduledTaskAllocation


class PlannedRoutineOccurrence(BaseModel):
    id: int | None = None
    routine_id: int
    title: str
    local_date: date
    starts_at: UTCResponseDateTime
    ends_at: UTCResponseDateTime | None = None
    status: str
    timezone: str
    persisted: bool


ConflictType = Literal[
    "event_overlap",
    "event_routine_overlap",
    "routine_overlap",
    "deadline_risk",
]
ConflictSeverity = Literal["high", "medium"]
ConflictEntityType = Literal["event", "routine_occurrence", "task"]


class ConflictEntity(BaseModel):
    entity_type: ConflictEntityType
    id: int | None = None
    routine_id: int | None = None
    local_date: date | None = None
    title: str
    starts_at: UTCResponseDateTime | None = None
    ends_at: UTCResponseDateTime | None = None
    due_at: UTCResponseDateTime | None = None


class ScheduleConflict(BaseModel):
    conflict_type: ConflictType
    severity: ConflictSeverity
    starts_at: UTCResponseDateTime
    ends_at: UTCResponseDateTime
    message: str
    items: list[ConflictEntity]


ProposalReasonCode = Literal[
    "overdue_task",
    "deadline_risk",
    "insufficient_contiguous_time",
    "routine_conflict",
]


class RescheduleProposal(BaseModel):
    target_type: Literal["task", "routine_occurrence"]
    entity_id: int | None = None
    routine_id: int | None = None
    local_date: date | None = None
    title: str
    reason_code: ProposalReasonCode
    priority: str = "normal"
    current_starts_at: UTCResponseDateTime | None = None
    current_ends_at: UTCResponseDateTime | None = None
    current_due_at: UTCResponseDateTime | None = None
    proposed_starts_at: UTCResponseDateTime | None = None
    proposed_ends_at: UTCResponseDateTime | None = None
    proposed_due_at: UTCResponseDateTime | None = None
    explanation: str


class DailyPlanningOrchestratorResponse(DailyPlanningResponse):
    generated_at: UTCResponseDateTime
    free_intervals: list[DailyPlanningInterval]
    task_results: list[DailyPlanningTaskResult]
    task_scheduling: TaskSchedulingResponse
    task_allocation: TaskAllocationResponse
    goals: list[GoalIntelligenceSummary]
    recommendations: list[Recommendation]
    routine_occurrences: list[PlannedRoutineOccurrence] = Field(default_factory=list)
    conflicts: list[ScheduleConflict] = Field(default_factory=list)
    reschedule_proposals: list[RescheduleProposal] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class WeeklyDaySchedule(BaseModel):
    plan_date: date
    free_intervals: list[DailyPlanningInterval]
    events: list[PlannedEvent]
    routine_occurrences: list[PlannedRoutineOccurrence]
    scheduled_tasks: list[ScheduledTaskAllocation]
    conflicts: list[ScheduleConflict]


class WeeklyPlanningResponse(BaseModel):
    start_date: date
    end_date: date
    timezone: str
    generated_at: UTCResponseDateTime
    days: list[WeeklyDaySchedule]
    total_free_minutes: int
    total_scheduled_task_minutes: int
    conflict_count: int
    unscheduled_tasks: list[UnscheduledTaskAllocation]
    reschedule_proposals: list[RescheduleProposal]

    model_config = ConfigDict(from_attributes=True)


class ScheduleConflictsResponse(BaseModel):
    start_date: date
    end_date: date
    timezone: str
    generated_at: UTCResponseDateTime
    conflicts: list[ScheduleConflict]


class RescheduleProposalsResponse(BaseModel):
    plan_date: date
    timezone: str
    generated_at: UTCResponseDateTime
    proposals: list[RescheduleProposal]
