from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.time import local_day_utc_bounds, normalize_persisted_datetime_for_response
from app.models.task import Task
from app.models.task_category import TaskCategory
from app.models.task_lifecycle_event import TaskLifecycleEvent
from app.models.user import User
from app.schemas.task_lifecycle import (
    TaskAnalyticsResponse,
    TaskCategoryProgress,
    TaskProgressBucket,
    TaskRescheduleInsight,
)


def _utc(value: datetime) -> datetime:
    return normalize_persisted_datetime_for_response(value)


def _period_start(value: date, granularity: str) -> date:
    if granularity == "weekly":
        return value - timedelta(days=value.weekday())
    return value.replace(day=1)


def _next_period(value: date, granularity: str) -> date:
    if granularity == "weekly":
        return value + timedelta(days=7)
    if value.month == 12:
        return date(value.year + 1, 1, 1)
    return date(value.year, value.month + 1, 1)


def _default_start_date(end_date: date, granularity: str) -> date:
    period_end = _period_start(end_date, granularity)
    if granularity == "weekly":
        return period_end - timedelta(days=7 * 7)
    year, month = period_end.year, period_end.month - 11
    while month <= 0:
        year -= 1
        month += 12
    return date(year, month, 1)


def build_task_analytics(
    db: Session,
    *,
    user: User,
    granularity: str = "weekly",
    start_date: date | None = None,
    end_date: date | None = None,
) -> TaskAnalyticsResponse:
    if granularity not in {"weekly", "monthly"}:
        raise HTTPException(status_code=422, detail="Invalid analytics granularity")
    today = datetime.now(timezone.utc).astimezone(ZoneInfo(user.timezone)).date()
    end_date = end_date or today
    start_date = start_date or _default_start_date(end_date, granularity)
    if start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must not be after end_date")
    if (end_date - start_date).days > 366:
        raise HTTPException(status_code=422, detail="Analytics date range cannot exceed 366 days")

    tasks = db.query(Task).filter(Task.user_id == user.id).all()
    visible = [task for task in tasks if task.deleted_at is None]
    now = datetime.now(timezone.utc)
    active_statuses = {"pending", "in_progress"}
    counts = Counter(task.status for task in visible)
    overdue = sum(
        1 for task in visible
        if task.status in active_statuses and task.due_at is not None and _utc(task.due_at) < now
    )
    denominator = len(visible) - counts["cancelled"]
    completion_percentage = round(100 * counts["completed"] / denominator, 2) if denominator else 0.0

    categories = {
        item.id: item.name
        for item in db.query(TaskCategory).filter(TaskCategory.user_id == user.id).all()
    }
    grouped: dict[int | None, list[Task]] = defaultdict(list)
    for category_id in categories:
        grouped[category_id]
    for task in visible:
        grouped[task.category_id if task.category_id in categories else None].append(task)
    category_stats: list[TaskCategoryProgress] = []
    for category_id, category_tasks in sorted(
        grouped.items(), key=lambda pair: (pair[0] is None, pair[0] or 0),
    ):
        category_counts = Counter(task.status for task in category_tasks)
        category_overdue = sum(
            1 for task in category_tasks
            if task.status in active_statuses and task.due_at is not None and _utc(task.due_at) < now
        )
        eligible = len(category_tasks) - category_counts["cancelled"]
        category_stats.append(TaskCategoryProgress(
            category_id=category_id,
            category_name=categories.get(category_id, "Uncategorized"),
            total=len(category_tasks),
            pending=category_counts["pending"],
            in_progress=category_counts["in_progress"],
            completed=category_counts["completed"],
            cancelled=category_counts["cancelled"],
            overdue=category_overdue,
            completion_percentage=round(100 * category_counts["completed"] / eligible, 2) if eligible else 0.0,
        ))

    local_zone = ZoneInfo(user.timezone)
    range_start, _ = local_day_utc_bounds(start_date, local_zone)
    _, range_end = local_day_utc_bounds(end_date + timedelta(days=1), local_zone)
    events = db.query(TaskLifecycleEvent).filter(
        TaskLifecycleEvent.user_id == user.id,
        TaskLifecycleEvent.occurred_at >= range_start,
        TaskLifecycleEvent.occurred_at < range_end,
    ).all()
    bucket_counts: dict[date, Counter] = defaultdict(Counter)
    bucket_start = _period_start(start_date, granularity)
    bucket_end = _period_start(end_date, granularity)
    cursor = bucket_start
    buckets: list[date] = []
    while cursor <= bucket_end:
        buckets.append(cursor)
        cursor = _next_period(cursor, granularity)
    for task in tasks:
        local_created = _utc(task.created_at).astimezone(local_zone).date()
        if start_date <= local_created <= end_date:
            bucket_counts[_period_start(local_created, granularity)]["created"] += 1
    for event in events:
        local_day = _utc(event.occurred_at).astimezone(local_zone).date()
        bucket = bucket_counts[_period_start(local_day, granularity)]
        if event.event_type == "rescheduled":
            bucket["rescheduled"] += 1
        elif event.event_type == "status_changed" and event.new_status == "completed":
            bucket["completed"] += 1

    all_reschedules = db.query(TaskLifecycleEvent.task_id).filter(
        TaskLifecycleEvent.user_id == user.id,
        TaskLifecycleEvent.event_type == "rescheduled",
    ).all()
    reschedule_counts = Counter(task_id for (task_id,) in all_reschedules)
    task_titles = {task.id: task.title for task in visible}
    repeated = [task_id for task_id, count in reschedule_counts.items()
                if count >= 2 and task_id in task_titles]
    repeated.sort(key=lambda task_id: (-reschedule_counts[task_id], task_id))

    return TaskAnalyticsResponse(
        timezone=user.timezone,
        as_of=now,
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,
        total_tasks_created=len(tasks),
        active_tasks=sum(task.deleted_at is None and task.status in active_statuses for task in tasks),
        pending=counts["pending"],
        in_progress=counts["in_progress"],
        completed=counts["completed"],
        cancelled=counts["cancelled"],
        overdue=overdue,
        deleted=len(tasks) - len(visible),
        completion_percentage=completion_percentage,
        rescheduled_in_period=sum(event.event_type == "rescheduled" for event in events),
        frequently_rescheduled_tasks=[
            TaskRescheduleInsight(
                task_id=task_id,
                title=task_titles[task_id],
                reschedule_count=reschedule_counts[task_id],
            )
            for task_id in repeated
        ],
        categories=category_stats,
        history=[TaskProgressBucket(
            period_start=period,
            created=bucket_counts[period]["created"],
            completed=bucket_counts[period]["completed"],
            rescheduled=bucket_counts[period]["rescheduled"],
        ) for period in buckets],
    )
