from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.models.goal import Goal
from app.models.resource_goal_links import GoalTask
from app.models.task import Task
from app.models.task_dependency import TaskDependency
from app.models.user import User
from app.schemas.task_scheduling import (
    SchedulingGoalAssociation,
    TaskSchedulingResponse,
    TaskSchedulingResult,
    UnmetPrerequisite,
)
from app.services.free_availability import (
    FreeTimeInterval,
    calculate_free_intervals,
)


ACTIVE_GOAL_STATUSES = {"not_started", "in_progress"}
DUE_SOON_HOURS = 24
GOAL_NEARING_DAYS = 7


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def build_task_schedule(
    db: Session,
    user_id: int,
    schedule_date: date | None = None,
    *,
    free_intervals: list[FreeTimeInterval] | None = None,
    evaluation_time: datetime | None = None,
) -> TaskSchedulingResponse:
    """Build a deterministic, read-only individual-fit evaluation for one local date.

    Free intervals are shared only by assessment: this result does not reserve
    an interval or allocate tasks without conflicts. Multiple tasks may receive
    the same suggested interval.

    For the current local date, overdue and due-soon comparisons use the actual
    generated instant. For a future schedule date, they use midnight at the start
    of that date in the user's IANA timezone, with due-soon covering the next 24
    hours. Goal-nearing uses schedule_date through schedule_date plus seven
    calendar days (inclusive), not today's date.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise LookupError("Scheduling user not found")

    try:
        user_timezone = ZoneInfo(user.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("The user's configured timezone is invalid") from exc

    generated_at = (
        _as_utc(evaluation_time)
        if evaluation_time is not None
        else datetime.now(timezone.utc)
    )
    if schedule_date is None:
        schedule_date = generated_at.astimezone(user_timezone).date()

    tasks = (
        db.query(Task)
        .filter(
            Task.user_id == user_id,
            Task.deleted_at.is_(None),
            Task.status.not_in(["completed", "cancelled"]),
        )
        .all()
    )

    task_ids = [task.id for task in tasks]

    dependencies = (
        db.query(TaskDependency)
        .filter(
            TaskDependency.user_id == user_id,
            TaskDependency.task_id.in_(task_ids) if task_ids else False,
        )
        .order_by(
            TaskDependency.task_id.asc(),
            TaskDependency.depends_on_task_id.asc(),
        )
        .all()
    )

    prerequisite_ids = sorted({item.depends_on_task_id for item in dependencies})
    prerequisites = {
        prerequisite.id: prerequisite
        for prerequisite in (
            db.query(Task)
            .filter(
                Task.user_id == user_id,
                Task.deleted_at.is_(None),
                Task.id.in_(prerequisite_ids) if prerequisite_ids else False,
            )
            .all()
        )
    }

    unmet_by_task: dict[int, list[UnmetPrerequisite]] = {
        task.id: [] for task in tasks
    }
    for dependency in dependencies:
        prerequisite = prerequisites.get(dependency.depends_on_task_id)
        if prerequisite is None:
            unmet_by_task[dependency.task_id].append(
                UnmetPrerequisite(
                    id=dependency.depends_on_task_id,
                    title=None,
                    status="unknown",
                )
            )
        elif prerequisite.status != "completed":
            unmet_by_task[dependency.task_id].append(
                UnmetPrerequisite(
                    id=prerequisite.id,
                    title=prerequisite.title,
                    status=prerequisite.status,
                )
            )

    goal_rows = (
        db.query(GoalTask.task_id, Goal)
        .join(Goal, Goal.id == GoalTask.goal_id)
        .filter(
            GoalTask.task_id.in_(task_ids) if task_ids else False,
            Goal.user_id == user_id,
        )
        .order_by(GoalTask.task_id.asc(), Goal.target_date.asc(), Goal.id.asc())
        .all()
    )

    goals_by_task: dict[int, list[Goal]] = {task.id: [] for task in tasks}
    for task_id, goal in goal_rows:
        goals_by_task[task_id].append(goal)

    goal_associations_by_task: dict[int, list[SchedulingGoalAssociation]] = {}
    for task in tasks:
        goal_associations_by_task[task.id] = [
            SchedulingGoalAssociation(
                id=goal.id,
                title=goal.title,
                status=goal.status,
                target_date=goal.target_date,
            )
            for goal in sorted(goals_by_task[task.id], key=lambda item: item.id)
        ]

    if free_intervals is None:
        free_intervals = calculate_free_intervals(
            db=db,
            user_id=user_id,
            target_date=schedule_date,
        )

    local_today = generated_at.astimezone(user_timezone).date()
    if schedule_date == local_today:
        urgency_reference = generated_at
    else:
        schedule_start_local = datetime.combine(
            schedule_date,
            time.min,
            tzinfo=user_timezone,
        )
        urgency_reference = schedule_start_local.astimezone(timezone.utc)

    due_soon_cutoff = urgency_reference + timedelta(hours=DUE_SOON_HOURS)
    goal_nearing_cutoff = schedule_date + timedelta(days=GOAL_NEARING_DAYS)

    def nearest_goal_target(task: Task) -> date | None:
        targets = [
            goal.target_date
            for goal in goals_by_task[task.id]
            if goal.status in ACTIVE_GOAL_STATUSES and goal.target_date is not None
        ]
        return min(targets) if targets else None

    def urgency_category(task: Task) -> str:
        if task.due_at is not None:
            due_at = _as_utc(task.due_at)
            if due_at < urgency_reference:
                return "overdue"
            if due_at <= due_soon_cutoff:
                return "due_soon"

        target = nearest_goal_target(task)
        if target is not None and schedule_date <= target <= goal_nearing_cutoff:
            return "goal_nearing"

        if task.due_at is not None:
            return "later_deadline"
        return "no_deadline"

    def task_due_key(task: Task) -> datetime:
        if task.due_at is None:
            return datetime.max.replace(tzinfo=timezone.utc)
        return _as_utc(task.due_at)

    def suggested_interval(task: Task):
        if task.estimated_duration_minutes is None:
            return None
        duration = timedelta(minutes=task.estimated_duration_minutes)
        for interval in free_intervals:
            if interval.ends_at - interval.starts_at >= duration:
                return interval
        return None

    priority_order = {"high": 0, "normal": 1, "low": 2}
    results: list[TaskSchedulingResult] = []

    urgency_order = {
        "overdue": 0,
        "due_soon": 1,
        "goal_nearing": 2,
        "later_deadline": 3,
        "no_deadline": 4,
    }

    for task in tasks:
        unmet = unmet_by_task[task.id]
        duration = task.estimated_duration_minutes
        interval = suggested_interval(task)

        if unmet:
            scheduling_status = "blocked"
            fits_available_time = None
            suggested_starts_at = None
            suggested_ends_at = None
            prerequisite_ids_text = ", ".join(str(item.id) for item in unmet)
            reason = f"Blocked by unmet prerequisite task(s): {prerequisite_ids_text}."
        elif duration is None:
            scheduling_status = "duration_unknown"
            fits_available_time = None
            suggested_starts_at = None
            suggested_ends_at = None
            reason = "Estimated duration is unknown."
        elif interval is None:
            scheduling_status = "no_contiguous_interval"
            fits_available_time = False
            suggested_starts_at = None
            suggested_ends_at = None
            reason = (
                f"No single available interval can accommodate the "
                f"{duration}-minute estimated duration."
            )
        else:
            scheduling_status = "ready"
            fits_available_time = True
            suggested_starts_at = interval.starts_at
            suggested_ends_at = interval.starts_at + timedelta(minutes=duration)
            reason = (
                "Fits in a contiguous available interval as an individual "
                "assessment; this interval is not reserved and may overlap "
                "suggestions for other tasks."
            )

        results.append(
            TaskSchedulingResult(
                id=task.id,
                title=task.title,
                status=task.status,
                priority=task.priority,
                urgency_category=urgency_category(task),
                blocked=bool(unmet),
                unmet_prerequisites=unmet,
                estimated_duration_minutes=duration,
                fits_available_time=fits_available_time,
                suggested_starts_at=suggested_starts_at,
                suggested_ends_at=suggested_ends_at,
                scheduling_status=scheduling_status,
                reason=reason,
                goal_associations=goal_associations_by_task[task.id],
            )
        )

    def nearest_active_goal_target(task: Task) -> date:
        targets = [
            goal.target_date
            for goal in goals_by_task[task.id]
            if goal.status in ACTIVE_GOAL_STATUSES and goal.target_date is not None
        ]
        return min(targets) if targets else date.max

    tasks_by_id = {task.id: task for task in tasks}

    results.sort(
        key=lambda result: (
            urgency_order[result.urgency_category],
            priority_order.get(result.priority, 3),
            nearest_active_goal_target(tasks_by_id[result.id]),
            task_due_key(tasks_by_id[result.id]),
            result.id,
        )
    )

    return TaskSchedulingResponse(
        schedule_date=schedule_date,
        timezone=user.timezone,
        generated_at=generated_at,
        tasks=results,
    )
