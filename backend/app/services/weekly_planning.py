from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.core.time import local_day_utc_bounds
from app.schemas.planning import PlannedEvent, PlannedTask
from app.schemas.daily_planning import (
    DailyPlanningInterval,
    PlannedRoutineOccurrence,
    RescheduleProposal,
    ScheduleConflict,
    WeeklyDaySchedule,
    WeeklyPlanningResponse,
)
from app.services.free_availability import (
    FreeTimeInterval,
    calculate_free_intervals,
)
from app.services.planning import build_daily_plan
from app.services.routine_occurrences import resolve_effective_occurrences_in_window
from app.services.scheduling_conflicts import (
    build_reschedule_proposals,
    detect_schedule_conflicts,
)
from app.services.task_allocation import allocate_tasks
from app.services.task_scheduling import build_task_schedule


@dataclass(frozen=True)
class _WeeklyDayData:
    plan_date: date
    evaluation_time: datetime
    events: list[PlannedEvent]
    tasks: list[PlannedTask]
    routines: list[PlannedRoutineOccurrence]
    free_intervals: list[FreeTimeInterval]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def build_weekly_planning(
    db: Session,
    user_id: int,
    start_date: date | None,
    *,
    timezone_name: str,
) -> WeeklyPlanningResponse:
    """Build a read-only seven-day plan with one shared task allocation.

    Each day's availability is calculated independently. The resulting free
    intervals are concatenated chronologically and tasks are allocated once
    across the complete week, so a task cannot appear in multiple day plans.
    """
    try:
        user_timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("The user's configured timezone is invalid") from exc

    generated_at = datetime.now(timezone.utc)
    local_today = generated_at.astimezone(user_timezone).date()
    if start_date is None:
        start_date = local_today - timedelta(days=local_today.weekday())
    if start_date > date.max - timedelta(days=7):
        raise ValueError("The weekly planning range exceeds the supported date range")

    day_data: list[_WeeklyDayData] = []
    for offset in range(7):
        plan_day = start_date + timedelta(days=offset)
        day_start, day_end = local_day_utc_bounds(plan_day, user_timezone)
        evaluation_time = generated_at if plan_day == local_today else day_start

        daily_plan = build_daily_plan(
            db=db,
            user_id=user_id,
            plan_date=plan_day,
            evaluation_time=evaluation_time,
        )
        if daily_plan.timezone != timezone_name:
            raise ValueError("The supplied timezone does not match the user's configured timezone")

        free_intervals = calculate_free_intervals(
            db=db,
            user_id=user_id,
            target_date=plan_day,
        )
        if plan_day < local_today:
            # Elapsed days remain visible for their fixed commitments, but
            # past availability must never be offered as a future task slot.
            free_intervals = []
        elif plan_day == local_today:
            clipped = []
            for interval in free_intervals:
                clipped_start = max(_as_utc(interval.starts_at), generated_at)
                clipped_end = _as_utc(interval.ends_at)
                if clipped_end > clipped_start:
                    clipped.append(
                        FreeTimeInterval(
                            starts_at=clipped_start,
                            ends_at=clipped_end,
                        )
                    )
            free_intervals = clipped
        effective_occurrences = resolve_effective_occurrences_in_window(
            db=db,
            user_id=user_id,
            window_start_utc=day_start,
            window_end_utc=day_end,
        )
        planned_routines = [
            PlannedRoutineOccurrence(
                id=item.id,
                routine_id=item.routine_id,
                title=item.title,
                local_date=item.local_date,
                starts_at=item.starts_at,
                ends_at=item.ends_at,
                status=item.status,
                timezone=item.timezone,
                persisted=item.persisted,
            )
            for item in effective_occurrences
        ]
        day_data.append(
            _WeeklyDayData(
                plan_date=plan_day,
                evaluation_time=evaluation_time,
                events=daily_plan.events,
                tasks=daily_plan.tasks,
                routines=planned_routines,
                free_intervals=free_intervals,
            )
        )

    all_free_intervals = sorted(
        [
            FreeTimeInterval(
                starts_at=_as_utc(interval.starts_at),
                ends_at=_as_utc(interval.ends_at),
            )
            for day in day_data
            for interval in day.free_intervals
        ],
        key=lambda item: (item.starts_at, item.ends_at),
    )

    allocation_reference_date = (
        local_today
        if start_date <= local_today <= start_date + timedelta(days=6)
        else start_date
    )
    weekly_task_schedule = build_task_schedule(
        db=db,
        user_id=user_id,
        schedule_date=allocation_reference_date,
        free_intervals=all_free_intervals,
        evaluation_time=generated_at,
    )
    weekly_allocation = allocate_tasks(weekly_task_schedule, all_free_intervals)

    weekly_tasks = day_data[0].tasks
    tasks_by_id = {task.id: task for task in weekly_tasks}
    scheduled_by_date: dict[date, list] = {
        start_date + timedelta(days=offset): [] for offset in range(7)
    }
    for allocation in weekly_allocation.scheduled_tasks:
        local_date = _as_utc(allocation.starts_at).astimezone(user_timezone).date()
        if local_date in scheduled_by_date:
            scheduled_by_date[local_date].append(allocation)

    conflicts_by_date: dict[date, list[ScheduleConflict]] = {}
    proposals_by_key: dict[tuple, RescheduleProposal] = {}

    for day in day_data:
        day_start, day_end = local_day_utc_bounds(day.plan_date, user_timezone)
        day_allocations = scheduled_by_date[day.plan_date]
        due_date_unscheduled = []
        for item in weekly_allocation.unscheduled_tasks:
            task = tasks_by_id.get(item.id)
            if task is None or task.due_at is None:
                continue
            due_local_date = _as_utc(task.due_at).astimezone(user_timezone).date()
            if due_local_date == day.plan_date or (
                due_local_date < start_date and day.plan_date == start_date
            ):
                due_date_unscheduled.append(item)

        day_conflicts = detect_schedule_conflicts(
            events=day.events,
            routine_occurrences=day.routines,
            scheduled_tasks=day_allocations,
            unscheduled_tasks=due_date_unscheduled,
            tasks=weekly_tasks,
            day_start_utc=day_start,
            day_end_utc=day_end,
            evaluation_time=day.evaluation_time,
        )
        conflicts_by_date[day.plan_date] = day_conflicts

        if day.plan_date < local_today:
            continue

        first_future_date = next(
            (item.plan_date for item in day_data if item.plan_date >= local_today),
            None,
        )
        proposal_unscheduled = (
            weekly_allocation.unscheduled_tasks
            if day.plan_date == first_future_date
            else []
        )
        proposal_task_ids = {
            allocation.id for allocation in day_allocations
        } | {item.id for item in proposal_unscheduled}
        proposal_tasks = [
            task for task in weekly_tasks if task.id in proposal_task_ids
        ]
        day_proposals = build_reschedule_proposals(
            db=db,
            user_id=user_id,
            target_date=day.plan_date,
            user_timezone=user_timezone,
            evaluation_time=day.evaluation_time,
            tasks=proposal_tasks,
            scheduled_tasks=day_allocations,
            unscheduled_tasks=proposal_unscheduled,
            conflicts=day_conflicts,
            routine_occurrences=day.routines,
            day_free_intervals=day.free_intervals,
            free_intervals_loader=calculate_free_intervals,
        )
        for proposal in day_proposals:
            key = (
                proposal.target_type,
                proposal.entity_id,
                proposal.routine_id,
                proposal.local_date,
                proposal.reason_code,
            )
            proposals_by_key.setdefault(key, proposal)

    weekly_days = [
        WeeklyDaySchedule(
            plan_date=day.plan_date,
            free_intervals=[
                DailyPlanningInterval(
                    starts_at=_as_utc(interval.starts_at),
                    ends_at=_as_utc(interval.ends_at),
                )
                for interval in day.free_intervals
            ],
            events=day.events,
            routine_occurrences=day.routines,
            scheduled_tasks=scheduled_by_date[day.plan_date],
            conflicts=conflicts_by_date[day.plan_date],
        )
        for day in day_data
    ]

    total_free_minutes = sum(
        int((interval.ends_at - interval.starts_at).total_seconds() // 60)
        for day in weekly_days
        for interval in day.free_intervals
    )
    total_scheduled_minutes = sum(
        allocation.duration_minutes
        for allocation in weekly_allocation.scheduled_tasks
    )
    conflict_count = sum(len(day.conflicts) for day in weekly_days)

    return WeeklyPlanningResponse(
        start_date=start_date,
        end_date=start_date + timedelta(days=6),
        timezone=timezone_name,
        generated_at=generated_at,
        days=weekly_days,
        total_free_minutes=total_free_minutes,
        total_scheduled_task_minutes=total_scheduled_minutes,
        conflict_count=conflict_count,
        unscheduled_tasks=weekly_allocation.unscheduled_tasks,
        reschedule_proposals=list(proposals_by_key.values()),
    )
