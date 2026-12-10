from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.types import UTCResponseDateTime


GoalInsightCode = Literal[
    "overdue_goal",
    "approaching_target_date",
    "overdue_contributing_work",
    "upcoming_contributing_work",
    "no_action_plan",
]

GoalInsightPriority = Literal["high", "normal", "low"]


class GoalTaskMetrics(BaseModel):
    total: int
    completed: int
    active: int
    overdue: int
    upcoming: int


class GoalResourceSummary(BaseModel):
    id: int
    title: str
    description: str | None
    resource_type: str
    uri: str | None


class GoalContextSummary(BaseModel):
    id: int
    context_type: str
    title: str
    value: str
    source: str


class GoalIntelligenceInsight(BaseModel):
    code: GoalInsightCode
    priority: GoalInsightPriority
    explanation: str
    suggested_action: str


class GoalIntelligenceSummary(BaseModel):
    id: int
    title: str
    description: str | None
    status: str
    target_date: date | None
    progress: int
    task_metrics: GoalTaskMetrics
    resources: list[GoalResourceSummary]
    context_items: list[GoalContextSummary]
    insights: list[GoalIntelligenceInsight]


class GoalIntelligenceResponse(BaseModel):
    generated_at: UTCResponseDateTime
    timezone: str
    goals: list[GoalIntelligenceSummary]

    model_config = ConfigDict(from_attributes=True)
