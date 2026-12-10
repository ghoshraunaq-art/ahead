from pydantic import BaseModel, ConfigDict

from app.schemas.goal_intelligence import GoalIntelligenceSummary
from app.schemas.planning import DailyPlanningResponse, PlannedTask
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


class DailyPlanningOrchestratorResponse(DailyPlanningResponse):
    generated_at: UTCResponseDateTime
    free_intervals: list[DailyPlanningInterval]
    task_results: list[DailyPlanningTaskResult]
    task_scheduling: TaskSchedulingResponse
    task_allocation: TaskAllocationResponse
    goals: list[GoalIntelligenceSummary]
    recommendations: list[Recommendation]

    model_config = ConfigDict(from_attributes=True)
