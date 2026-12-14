from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.models.context import ContextItem
from app.models.goal import Goal
from app.models.resource import Resource
from app.models.resource_goal_links import GoalContext, GoalTask, ResourceContext
from app.models.task import Task
from app.models.user import User
from app.schemas.goal_intelligence import (
    GoalContextSummary,
    GoalIntelligenceInsight,
    GoalIntelligenceResponse,
    GoalIntelligenceSummary,
    GoalResourceSummary,
    GoalTaskMetrics,
)


ACTIVE_GOAL_STATUSES = {"not_started", "in_progress"}
ACTIVE_TASK_STATUSES = {"pending", "in_progress"}


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _goal_insights(
    goal: Goal,
    metrics: GoalTaskMetrics,
    *,
    local_today,
    target_cutoff,
) -> list[GoalIntelligenceInsight]:
    if goal.status not in ACTIVE_GOAL_STATUSES:
        return []

    insights: list[GoalIntelligenceInsight] = []

    if goal.target_date is not None:
        if goal.target_date < local_today:
            insights.append(
                GoalIntelligenceInsight(
                    code="overdue_goal",
                    priority="high",
                    explanation=(
                        f'The target date for "{goal.title}" was '
                        f"{goal.target_date.isoformat()}."
                    ),
                    suggested_action=(
                        "Review the target date and decide whether to "
                        "continue, revise, or complete this goal."
                    ),
                )
            )
        elif goal.target_date <= target_cutoff:
            insights.append(
                GoalIntelligenceInsight(
                    code="approaching_target_date",
                    priority="normal",
                    explanation=(
                        f'"{goal.title}" has a target date of '
                        f"{goal.target_date.isoformat()}, within the next "
                        "seven local calendar days."
                    ),
                    suggested_action=(
                        "Review the remaining work and adjust your plan "
                        "if needed."
                    ),
                )
            )

    if metrics.overdue > 0:
        insights.append(
            GoalIntelligenceInsight(
                code="overdue_contributing_work",
                priority="high",
                explanation=(
                    f'"{goal.title}" has {metrics.overdue} overdue '
                    "contributing task(s)."
                ),
                suggested_action=(
                    "Review the overdue tasks and update their status or "
                    "deadlines."
                ),
            )
        )

    if metrics.upcoming > 0:
        insights.append(
            GoalIntelligenceInsight(
                code="upcoming_contributing_work",
                priority="normal",
                explanation=(
                    f'"{goal.title}" has {metrics.upcoming} contributing '
                    "task(s) due within the next seven days."
                ),
                suggested_action=(
                    "Review the upcoming tasks and decide when to work on them."
                ),
            )
        )

    if metrics.total == 0:
        insights.append(
            GoalIntelligenceInsight(
                code="no_action_plan",
                priority="low",
                explanation=f'"{goal.title}" has no linked tasks.',
                suggested_action=(
                    "Add a task that contributes to this goal when you are ready."
                ),
            )
        )

    return insights


def build_goal_intelligence(
    db: Session,
    user_id: int,
    *,
    evaluation_time: datetime | None = None,
) -> GoalIntelligenceResponse:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise LookupError("Goal intelligence user not found")

    try:
        user_timezone = ZoneInfo(user.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("The user's configured timezone is invalid") from exc

    generated_at = (
        _as_utc(evaluation_time)
        if evaluation_time is not None
        else datetime.now(timezone.utc)
    )
    local_now = generated_at.astimezone(user_timezone)
    local_today = local_now.date()
    target_cutoff = local_today + timedelta(days=7)
    task_cutoff_local = local_now + timedelta(days=7)

    goals = (
        db.query(Goal)
        .filter(Goal.user_id == user_id)
        .order_by(Goal.id.asc())
        .all()
    )
    if not goals:
        return GoalIntelligenceResponse(
            generated_at=generated_at,
            timezone=user.timezone,
            goals=[],
        )

    goal_ids = [goal.id for goal in goals]

    task_rows = (
        db.query(GoalTask.goal_id, Task)
        .join(Goal, Goal.id == GoalTask.goal_id)
        .join(Task, Task.id == GoalTask.task_id)
        .filter(
            GoalTask.goal_id.in_(goal_ids),
            Goal.user_id == user_id,
            Task.user_id == user_id,
            Task.deleted_at.is_(None),
        )
        .order_by(GoalTask.goal_id.asc(), Task.id.asc())
        .all()
    )
    tasks_by_goal: dict[int, list[Task]] = defaultdict(list)
    for goal_id, task in task_rows:
        tasks_by_goal[goal_id].append(task)

    context_rows = (
        db.query(GoalContext.goal_id, ContextItem)
        .join(Goal, Goal.id == GoalContext.goal_id)
        .join(ContextItem, ContextItem.id == GoalContext.context_id)
        .filter(
            GoalContext.goal_id.in_(goal_ids),
            Goal.user_id == user_id,
            ContextItem.user_id == user_id,
        )
        .order_by(
            GoalContext.goal_id.asc(),
            ContextItem.created_at.desc(),
            ContextItem.id.asc(),
        )
        .all()
    )
    contexts_by_goal: dict[int, list[ContextItem]] = defaultdict(list)
    for goal_id, context_item in context_rows:
        contexts_by_goal[goal_id].append(context_item)

    resource_rows = (
        db.query(GoalContext.goal_id, Resource)
        .join(Goal, Goal.id == GoalContext.goal_id)
        .join(ContextItem, ContextItem.id == GoalContext.context_id)
        .join(ResourceContext, ResourceContext.context_id == ContextItem.id)
        .join(Resource, Resource.id == ResourceContext.resource_id)
        .filter(
            GoalContext.goal_id.in_(goal_ids),
            Goal.user_id == user_id,
            ContextItem.user_id == user_id,
            Resource.user_id == user_id,
        )
        .order_by(
            GoalContext.goal_id.asc(),
            Resource.title.asc(),
            Resource.id.asc(),
            ContextItem.id.asc(),
        )
        .all()
    )
    resources_by_goal: dict[int, dict[int, Resource]] = defaultdict(dict)
    for goal_id, resource in resource_rows:
        resources_by_goal[goal_id][resource.id] = resource

    goal_summaries: list[GoalIntelligenceSummary] = []
    for goal in goals:
        linked_tasks = tasks_by_goal.get(goal.id, [])
        completed_count = sum(task.status == "completed" for task in linked_tasks)
        active_tasks = [
            task for task in linked_tasks if task.status in ACTIVE_TASK_STATUSES
        ]
        overdue_count = 0
        upcoming_count = 0

        for task in active_tasks:
            if task.due_at is None:
                continue
            due_local = _as_utc(task.due_at).astimezone(user_timezone)
            if due_local < local_now:
                overdue_count += 1
            elif due_local <= task_cutoff_local:
                upcoming_count += 1

        metrics = GoalTaskMetrics(
            total=len(linked_tasks),
            completed=completed_count,
            active=len(active_tasks),
            overdue=overdue_count,
            upcoming=upcoming_count,
        )
        linked_resources = list(resources_by_goal.get(goal.id, {}).values())

        goal_summaries.append(
            GoalIntelligenceSummary(
                id=goal.id,
                title=goal.title,
                description=goal.description,
                status=goal.status,
                target_date=goal.target_date,
                progress=goal.progress,
                task_metrics=metrics,
                resources=[
                    GoalResourceSummary(
                        id=resource.id,
                        title=resource.title,
                        description=resource.description,
                        resource_type=resource.resource_type,
                        uri=resource.uri,
                    )
                    for resource in linked_resources
                ],
                context_items=[
                    GoalContextSummary(
                        id=context_item.id,
                        context_type=context_item.context_type,
                        title=context_item.title,
                        value=context_item.value,
                        source=context_item.source,
                    )
                    for context_item in contexts_by_goal.get(goal.id, [])
                ],
                insights=_goal_insights(
                    goal,
                    metrics,
                    local_today=local_today,
                    target_cutoff=target_cutoff,
                ),
            )
        )

    return GoalIntelligenceResponse(
        generated_at=generated_at,
        timezone=user.timezone,
        goals=goal_summaries,
    )
