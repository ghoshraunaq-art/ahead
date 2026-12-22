from datetime import date, datetime, timezone
from typing import TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.core.time import local_day_utc_bounds
from app.schemas.daily_planning import (
    DailyPlanningInterval,
    DailyPlanningOrchestratorResponse,
    DailyPlanningTaskResult,
    PlannedRoutineOccurrence,
)
from app.services.free_availability import calculate_free_intervals
from app.services.routine_occurrences import resolve_effective_occurrences_in_window
from app.services.scheduling_conflicts import (
    build_reschedule_proposals,
    detect_schedule_conflicts,
)
from app.services.goal_intelligence import build_goal_intelligence
from app.services.planning import build_daily_plan
from app.services.recommendations import generate_recommendations
from app.services.task_allocation import allocate_tasks
from app.services.task_scheduling import build_task_schedule


_TaskResult = TypeVar("_TaskResult")


class DailyPlanningConsistencyError(ValueError):
    """Raised when composed daily-planning services return inconsistent task IDs."""


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _index_unique_ids(items: list[_TaskResult], *, source: str) -> dict[int, _TaskResult]:
    indexed: dict[int, _TaskResult] = {}
    for item in items:
        item_id = item.id
        if item_id in indexed:
            raise DailyPlanningConsistencyError(
                f"{source} returned duplicate task ID {item_id}"
            )
        indexed[item_id] = item
    return indexed


def build_daily_planning(
    db: Session,
    user_id: int,
    plan_date: date | None = None,
    *,
    timezone_name: str,
) -> DailyPlanningOrchestratorResponse:
    """Compose a read-only, deterministic daily planning result.

    ``timezone_name`` is supplied from the authenticated user by the route so
    orchestration does not add a separate user lookup. Existing service calls
    retain their own ownership checks and reads.
    """
    try:
        user_timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("The user's configured timezone is invalid") from exc

    now_utc = datetime.now(timezone.utc)
    local_today = now_utc.astimezone(user_timezone).date()
    resolved_plan_date = plan_date or local_today

    if resolved_plan_date == local_today:
        evaluation_time = now_utc
    else:
        evaluation_time, _ = local_day_utc_bounds(
            resolved_plan_date,
            user_timezone,
        )

    daily_plan = build_daily_plan(
        db=db,
        user_id=user_id,
        plan_date=resolved_plan_date,
        evaluation_time=evaluation_time,
    )
    if daily_plan.timezone != timezone_name:
        raise DailyPlanningConsistencyError(
            "The supplied timezone does not match the user's configured timezone"
        )

    free_intervals = calculate_free_intervals(
        db=db,
        user_id=user_id,
        target_date=resolved_plan_date,
    )
    task_scheduling = build_task_schedule(
        db=db,
        user_id=user_id,
        schedule_date=resolved_plan_date,
        free_intervals=free_intervals,
        evaluation_time=evaluation_time,
    )
    task_allocation = allocate_tasks(task_scheduling, free_intervals)
    goal_intelligence = build_goal_intelligence(
        db=db,
        user_id=user_id,
        evaluation_time=evaluation_time,
    )
    recommendation_response = generate_recommendations(
        db=db,
        user_id=user_id,
        evaluation_time=evaluation_time,
    )

    planned_by_id = _index_unique_ids(
        daily_plan.tasks,
        source="Daily planning",
    )
    scheduling_by_id = _index_unique_ids(
        task_scheduling.tasks,
        source="Task scheduling",
    )
    allocation_entries = (
        task_allocation.scheduled_tasks + task_allocation.unscheduled_tasks
    )
    allocation_by_id = _index_unique_ids(
        allocation_entries,
        source="Task allocation",
    )

    planned_ids = set(planned_by_id)
    scheduling_ids = set(scheduling_by_id)
    allocation_ids = set(allocation_by_id)

    if planned_ids != scheduling_ids:
        raise DailyPlanningConsistencyError(
            "Daily planning and task scheduling returned different task IDs "
            f"(missing from scheduling: {sorted(planned_ids - scheduling_ids)}; "
            f"unexpected in scheduling: {sorted(scheduling_ids - planned_ids)})"
        )
    if planned_ids != allocation_ids:
        raise DailyPlanningConsistencyError(
            "Daily planning and task allocation returned different task IDs "
            f"(missing from allocation: {sorted(planned_ids - allocation_ids)}; "
            f"unexpected in allocation: {sorted(allocation_ids - planned_ids)})"
        )

    task_results = [
        DailyPlanningTaskResult(
            task=planned_task,
            scheduling=scheduling_by_id[task_id],
            allocation=allocation_by_id[task_id],
        )
        for task_id, planned_task in planned_by_id.items()
    ]

    day_start_utc, day_end_utc = local_day_utc_bounds(
        resolved_plan_date,
        user_timezone,
    )
    effective_occurrences = resolve_effective_occurrences_in_window(
        db=db,
        user_id=user_id,
        window_start_utc=day_start_utc,
        window_end_utc=day_end_utc,
    )
    planned_routines = [
        PlannedRoutineOccurrence(
            id=occurrence.id,
            routine_id=occurrence.routine_id,
            title=occurrence.title,
            local_date=occurrence.local_date,
            starts_at=occurrence.starts_at,
            ends_at=occurrence.ends_at,
            status=occurrence.status,
            timezone=occurrence.timezone,
            persisted=occurrence.persisted,
        )
        for occurrence in effective_occurrences
    ]

    conflicts = detect_schedule_conflicts(
        events=daily_plan.events,
        routine_occurrences=planned_routines,
        scheduled_tasks=task_allocation.scheduled_tasks,
        unscheduled_tasks=task_allocation.unscheduled_tasks,
        tasks=daily_plan.tasks,
        day_start_utc=day_start_utc,
        day_end_utc=day_end_utc,
        evaluation_time=evaluation_time,
    )
    reschedule_proposals = build_reschedule_proposals(
        db=db,
        user_id=user_id,
        target_date=resolved_plan_date,
        user_timezone=user_timezone,
        evaluation_time=evaluation_time,
        tasks=daily_plan.tasks,
        scheduled_tasks=task_allocation.scheduled_tasks,
        unscheduled_tasks=task_allocation.unscheduled_tasks,
        conflicts=conflicts,
        routine_occurrences=planned_routines,
        day_free_intervals=free_intervals,
        free_intervals_loader=calculate_free_intervals,
    )

    return DailyPlanningOrchestratorResponse(
        **daily_plan.model_dump(),
        generated_at=evaluation_time,
        free_intervals=[
            DailyPlanningInterval(
                starts_at=_as_utc(interval.starts_at),
                ends_at=_as_utc(interval.ends_at),
            )
            for interval in free_intervals
        ],
        task_results=task_results,
        task_scheduling=task_scheduling,
        task_allocation=task_allocation,
        goals=goal_intelligence.goals,
        recommendations=recommendation_response.recommendations,
        routine_occurrences=planned_routines,
        conflicts=conflicts,
        reschedule_proposals=reschedule_proposals,
    )
