from datetime import timedelta, timezone

from app.schemas.task_allocation import (
    ScheduledTaskAllocation,
    TaskAllocationResponse,
    UnscheduledTaskAllocation,
)
from app.schemas.task_scheduling import TaskSchedulingResponse
from app.services.free_availability import FreeTimeInterval


def _as_utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def allocate_tasks(
    schedule: TaskSchedulingResponse,
    free_intervals: list[FreeTimeInterval],
) -> TaskAllocationResponse:
    """Allocate ranked tasks into the earliest available non-overlapping intervals.

    This pure function does not reserve or persist time.  It produces one
    deterministic allocation attempt using the input ranking; tasks that have
    satisfiable prerequisites are visited before their dependents.
    """
    normalized_intervals: list[list] = []
    for interval in free_intervals:
        if interval is None:
            continue
        try:
            start = _as_utc(interval.starts_at)
            end = _as_utc(interval.ends_at)
        except (AttributeError, ValueError, TypeError):
            continue
        if end <= start:
            continue
        normalized_intervals.append([start, end])

    normalized_intervals.sort(key=lambda item: (item[0], item[1]))
    merged_intervals: list[list] = []
    for start, end in normalized_intervals:
        if not merged_intervals:
            merged_intervals.append([start, end])
            continue
        previous_start, previous_end = merged_intervals[-1]
        if start <= previous_end:
            merged_intervals[-1] = [previous_start, max(previous_end, end)]
        else:
            merged_intervals.append([start, end])

    tasks_by_id = {task.id: task for task in schedule.tasks}
    completed_ids = {
        task.id for task in schedule.tasks if task.status == "completed"
    }
    scheduled_ids: set[int] = set()
    pending = [
        task
        for task in schedule.tasks
        if task.status not in {"completed", "cancelled"}
    ]
    scheduled: list[ScheduledTaskAllocation] = []
    unscheduled_by_id: dict[int, UnscheduledTaskAllocation] = {}

    def dependency_readiness(task) -> tuple[bool, list[int]]:
        blockers: set[int] = set()
        eligible = True

        for unmet in task.unmet_prerequisites:
            prerequisite_id = unmet.id
            prerequisite = tasks_by_id.get(prerequisite_id)

            if unmet.status in {"cancelled", "unknown"}:
                blockers.add(prerequisite_id)
                eligible = False
                continue
            if prerequisite is not None and prerequisite.status == "cancelled":
                blockers.add(prerequisite_id)
                eligible = False
                continue
            if unmet.status == "completed" or prerequisite_id in completed_ids:
                continue
            if prerequisite is None:
                blockers.add(prerequisite_id)
                eligible = False
                continue
            if prerequisite_id not in scheduled_ids:
                blockers.add(prerequisite_id)
                eligible = False

        return eligible, sorted(blockers)

    def allocate_eligible_task(task) -> None:
        duration = task.estimated_duration_minutes
        if duration is None:
            unscheduled_by_id[task.id] = UnscheduledTaskAllocation(
                id=task.id,
                title=task.title,
                duration_minutes=None,
                reason_code="duration_unknown",
                explanation="Task duration is unknown and cannot be allocated.",
                unresolved_prerequisite_ids=[],
            )
            return

        if duration <= 0:
            unscheduled_by_id[task.id] = UnscheduledTaskAllocation(
                id=task.id,
                title=task.title,
                duration_minutes=duration,
                reason_code="insufficient_contiguous_time",
                explanation="Task duration must be positive to allocate time.",
                unresolved_prerequisite_ids=[],
            )
            return

        duration_delta = timedelta(minutes=duration)
        for interval in merged_intervals:
            start, end = interval
            if end - start >= duration_delta:
                allocated_start = start
                allocated_end = start + duration_delta
                interval[0] = allocated_end
                scheduled_ids.add(task.id)
                scheduled.append(
                    ScheduledTaskAllocation(
                        id=task.id,
                        title=task.title,
                        status=task.status,
                        priority=task.priority,
                        urgency_category=task.urgency_category,
                        starts_at=allocated_start,
                        ends_at=allocated_end,
                        duration_minutes=duration,
                        explanation="Allocated to the earliest available contiguous interval with sufficient duration.",
                    )
                )
                return

        unscheduled_by_id[task.id] = UnscheduledTaskAllocation(
            id=task.id,
            title=task.title,
            duration_minutes=duration,
            reason_code="insufficient_contiguous_time",
            explanation=(
                "No remaining contiguous free interval can accommodate "
                "this task's duration."
            ),
            unresolved_prerequisite_ids=[],
        )

    while pending:
        eligible_index = None
        for index, task in enumerate(pending):
            eligible, _ = dependency_readiness(task)
            if eligible:
                eligible_index = index
                break

        if eligible_index is None:
            for task in pending:
                _, blockers = dependency_readiness(task)
                unscheduled_by_id[task.id] = UnscheduledTaskAllocation(
                    id=task.id,
                    title=task.title,
                    duration_minutes=task.estimated_duration_minutes,
                    reason_code="unresolved_dependencies",
                    explanation=(
                        "Task dependencies remain unresolved; the task is "
                        "blocked by an unallocated prerequisite or dependency cycle."
                    ),
                    unresolved_prerequisite_ids=blockers,
                )
            break

        task = pending.pop(eligible_index)
        allocate_eligible_task(task)

    # Keep scheduled entries in actual allocation order. A lower-ranked
    # prerequisite may therefore precede a dependent in this proposed schedule;
    # independent tasks otherwise remain in input ranking order.
    unscheduled = [
        unscheduled_by_id[task.id]
        for task in schedule.tasks
        if task.id in unscheduled_by_id
    ]

    return TaskAllocationResponse(
        schedule_date=schedule.schedule_date,
        timezone=schedule.timezone,
        generated_at=_as_utc(schedule.generated_at),
        scheduled_tasks=scheduled,
        unscheduled_tasks=unscheduled,
    )
