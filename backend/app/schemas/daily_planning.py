from datetime import datetime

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


class DailyPlanningInterval(BaseModel):
    starts_at: datetime
    ends_at: datetime


class DailyPlanningTaskResult(BaseModel):
    task: PlannedTask
    scheduling: TaskSchedulingResult
    allocation: ScheduledTaskAllocation | UnscheduledTaskAllocation


class DailyPlanningOrchestratorResponse(DailyPlanningResponse):
    generated_at: datetime
    free_intervals: list[DailyPlanningInterval]
    task_results: list[DailyPlanningTaskResult]
    task_scheduling: TaskSchedulingResponse
    task_allocation: TaskAllocationResponse
    goals: list[GoalIntelligenceSummary]
    recommendations: list[Recommendation]

    model_config = ConfigDict(from_attributes=True)
