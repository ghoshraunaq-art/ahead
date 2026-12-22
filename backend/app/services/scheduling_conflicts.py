from datetime import date, datetime, timedelta, timezone
from typing import Callable, Sequence
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.time import local_day_utc_bounds
from app.schemas.daily_planning import (
    ConflictEntity,
    PlannedRoutineOccurrence,
    RescheduleProposal,
    ScheduleConflict,
)
from app.schemas.planning import PlannedEvent, PlannedTask
from app.schemas.task_allocation import ScheduledTaskAllocation, UnscheduledTaskAllocation
from app.services.free_availability import FreeTimeInterval


DEFAULT_OVERDUE_BLOCK_MINUTES = 30
PRIORITY_RANK = {"high": 0, "normal": 1, "low": 2}


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _overlap_window(
    start_a: datetime,
    end_a: datetime,
    start_b: datetime,
    end_b: datetime,
) -> tuple[datetime, datetime] | None:
    overlap_start = max(start_a, start_b)
    overlap_end = min(end_a, end_b)
    if overlap_end > overlap_start:
        return overlap_start, overlap_end
    return None


def detect_schedule_conflicts(
    *,
    events: Sequence[PlannedEvent],
    routine_occurrences: Sequence[PlannedRoutineOccurrence],
    scheduled_tasks: Sequence[ScheduledTaskAllocation] = (),
    unscheduled_tasks: Sequence[UnscheduledTaskAllocation] = (),
    tasks: Sequence[PlannedTask] = (),
    day_start_utc: datetime | None = None,
    day_end_utc: datetime | None = None,
    evaluation_time: datetime | None = None,
) -> list[ScheduleConflict]:
    """Detect deterministic time overlaps and deadline risks on a schedule."""
    conflicts: list[ScheduleConflict] = []

    timed_events = [
        (event, _as_utc(event.starts_at), _as_utc(event.ends_at))
        for event in events
        if event.ends_at is not None and _as_utc(event.ends_at) > _as_utc(event.starts_at)
    ]
    active_routines = [
        (occ, _as_utc(occ.starts_at), _as_utc(occ.ends_at))
        for occ in routine_occurrences
        if occ.status == "scheduled"
        and occ.ends_at is not None
        and _as_utc(occ.ends_at) > _as_utc(occ.starts_at)
    ]

    for index, (first, first_start, first_end) in enumerate(timed_events):
        for second, second_start, second_end in timed_events[index + 1 :]:
            overlap = _overlap_window(first_start, first_end, second_start, second_end)
            if overlap is None:
                continue
            conflicts.append(
                ScheduleConflict(
                    conflict_type="event_overlap",
                    severity="high",
                    starts_at=overlap[0],
                    ends_at=overlap[1],
                    message=f'Events "{first.title}" and "{second.title}" overlap.',
                    items=[
                        ConflictEntity(
                            entity_type="event",
                            id=first.id,
                            title=first.title,
                            starts_at=first_start,
                            ends_at=first_end,
                        ),
                        ConflictEntity(
                            entity_type="event",
                            id=second.id,
                            title=second.title,
                            starts_at=second_start,
                            ends_at=second_end,
                        ),
                    ],
                )
            )

    for event, event_start, event_end in timed_events:
        for occ, occ_start, occ_end in active_routines:
            overlap = _overlap_window(event_start, event_end, occ_start, occ_end)
            if overlap is None:
                continue
            conflicts.append(
                ScheduleConflict(
                    conflict_type="event_routine_overlap",
                    severity="high",
                    starts_at=overlap[0],
                    ends_at=overlap[1],
                    message=(
                        f'Event "{event.title}" overlaps routine occurrence "{occ.title}".'
                    ),
                    items=[
                        ConflictEntity(
                            entity_type="event",
                            id=event.id,
                            title=event.title,
                            starts_at=event_start,
                            ends_at=event_end,
                        ),
                        ConflictEntity(
                            entity_type="routine_occurrence",
                            id=occ.id,
                            routine_id=occ.routine_id,
                            local_date=occ.local_date,
                            title=occ.title,
                            starts_at=occ_start,
                            ends_at=occ_end,
                        ),
                    ],
                )
            )

    for index, (first, first_start, first_end) in enumerate(active_routines):
        for second, second_start, second_end in active_routines[index + 1 :]:
            overlap = _overlap_window(first_start, first_end, second_start, second_end)
            if overlap is None:
                continue
            conflicts.append(
                ScheduleConflict(
                    conflict_type="routine_overlap",
                    severity="medium",
                    starts_at=overlap[0],
                    ends_at=overlap[1],
                    message=(
                        f'Routine occurrences "{first.title}" and "{second.title}" overlap.'
                    ),
                    items=[
                        ConflictEntity(
                            entity_type="routine_occurrence",
                            id=first.id,
                            routine_id=first.routine_id,
                            local_date=first.local_date,
                            title=first.title,
                            starts_at=first_start,
                            ends_at=first_end,
                        ),
                        ConflictEntity(
                            entity_type="routine_occurrence",
                            id=second.id,
                            routine_id=second.routine_id,
                            local_date=second.local_date,
                            title=second.title,
                            starts_at=second_start,
                            ends_at=second_end,
                        ),
                    ],
                )
            )

    tasks_by_id = {task.id: task for task in tasks}
    for alloc in scheduled_tasks:
        task = tasks_by_id.get(alloc.id)
        if task is None or task.due_at is None:
            continue
        due_utc = _as_utc(task.due_at)
        alloc_start = _as_utc(alloc.starts_at)
        alloc_end = _as_utc(alloc.ends_at)
        if alloc_end > due_utc:
            conflicts.append(
                ScheduleConflict(
                    conflict_type="deadline_risk",
                    severity="high",
                    starts_at=min(alloc_start, due_utc),
                    ends_at=max(alloc_end, due_utc),
                    message=(
                        f'Task "{task.title}" is allocated to finish after its deadline.'
                    ),
                    items=[
                        ConflictEntity(
                            entity_type="task",
                            id=task.id,
                            title=task.title,
                            starts_at=alloc_start,
                            ends_at=alloc_end,
                            due_at=due_utc,
                        )
                    ],
                )
            )

    cutoff = (
        day_end_utc + timedelta(hours=24)
        if day_end_utc is not None
        else (_as_utc(evaluation_time) + timedelta(hours=24) if evaluation_time else None)
    )
    for unscheduled in unscheduled_tasks:
        if unscheduled.reason_code != "insufficient_contiguous_time":
            continue
        task = tasks_by_id.get(unscheduled.id)
        if task is None or task.due_at is None:
            continue
        due_utc = _as_utc(task.due_at)
        if cutoff is None or due_utc <= cutoff:
            window_start = (
                min(due_utc, day_start_utc) if day_start_utc is not None else due_utc
            )
            window_end = max(due_utc, window_start + timedelta(minutes=1))
            conflicts.append(
                ScheduleConflict(
                    conflict_type="deadline_risk",
                    severity="high",
                    starts_at=window_start,
                    ends_at=window_end,
                    message=(
                        f'Task "{task.title}" has insufficient contiguous free time before its deadline.'
                    ),
                    items=[
                        ConflictEntity(
                            entity_type="task",
                            id=task.id,
                            title=task.title,
                            due_at=due_utc,
                        )
                    ],
                )
            )

    conflicts.sort(
        key=lambda item: (
            0 if item.severity == "high" else 1,
            item.starts_at,
            item.conflict_type,
            item.message,
        )
    )
    return conflicts


def _reserve_slot(
    mutable_slots: list[list[datetime]],
    duration: timedelta,
    *,
    earliest_start: datetime | None = None,
) -> tuple[datetime, datetime] | None:
    for slot in mutable_slots:
        start, end = slot
        candidate_start = max(start, earliest_start) if earliest_start else start
        if end - candidate_start >= duration:
            allocated_end = candidate_start + duration
            if candidate_start == start:
                slot[0] = allocated_end
            else:
                # Split leading sub-slot so earlier free time remains available.
                slot[1] = candidate_start
                if allocated_end < end:
                    mutable_slots.append([allocated_end, end])
                    mutable_slots.sort(key=lambda item: (item[0], item[1]))
            return candidate_start, allocated_end
    return None


def build_reschedule_proposals(
    db: Session,
    user_id: int,
    target_date: date,
    *,
    user_timezone: ZoneInfo,
    evaluation_time: datetime,
    tasks: Sequence[PlannedTask],
    scheduled_tasks: Sequence[ScheduledTaskAllocation],
    unscheduled_tasks: Sequence[UnscheduledTaskAllocation],
    conflicts: Sequence[ScheduleConflict],
    routine_occurrences: Sequence[PlannedRoutineOccurrence],
    day_free_intervals: Sequence[FreeTimeInterval],
    free_intervals_loader: Callable[[Session, int, date], list[FreeTimeInterval]],
    lookahead_days: int = 7,
) -> list[RescheduleProposal]:
    """Generate non-mutating rescheduling proposals for overdue, tight, or conflicted items."""
    now_utc = _as_utc(evaluation_time)
    local_today = now_utc.astimezone(user_timezone).date()
    scheduled_by_id = {item.id: item for item in scheduled_tasks}
    unscheduled_by_id = {item.id: item for item in unscheduled_tasks}

    candidate_tasks: list[tuple[PlannedTask, str]] = []
    for task in tasks:
        if task.due_at is not None and _as_utc(task.due_at) < now_utc:
            candidate_tasks.append((task, "overdue_task"))
            continue
        alloc = scheduled_by_id.get(task.id)
        if alloc is not None and task.due_at is not None and _as_utc(alloc.ends_at) > _as_utc(task.due_at):
            candidate_tasks.append((task, "deadline_risk"))
            continue
        unscheduled = unscheduled_by_id.get(task.id)
        if unscheduled is not None and unscheduled.reason_code == "insufficient_contiguous_time":
            candidate_tasks.append((task, "insufficient_contiguous_time"))

    conflicted_occurrences: dict[tuple[int, date], PlannedRoutineOccurrence] = {}
    for conflict in conflicts:
        if conflict.conflict_type not in {"event_routine_overlap", "routine_overlap"}:
            continue
        occ_entities = [
            entity for entity in conflict.items if entity.entity_type == "routine_occurrence"
        ]
        # For two routines, shift the occurrence that starts later. Resolve
        # ties deterministically by routine ID and local date, not input order.
        selected = occ_entities
        if conflict.conflict_type == "routine_overlap" and occ_entities:
            selected = [
                max(
                    occ_entities,
                    key=lambda entity: (
                        _as_utc(entity.starts_at) if entity.starts_at else datetime.min.replace(tzinfo=timezone.utc),
                        entity.routine_id or -1,
                        entity.local_date or date.min,
                    ),
                )
            ]
        for entity in selected:
            for occ in routine_occurrences:
                if (
                    occ.routine_id == entity.routine_id
                    and occ.id == entity.id
                    and occ.local_date == entity.local_date
                    and occ.ends_at is not None
                ):
                    conflicted_occurrences[(occ.routine_id, occ.local_date)] = occ

    if not candidate_tasks and not conflicted_occurrences:
        return []

    day_slots_cache: dict[date, list[list[datetime]]] = {
        target_date: [
            [_as_utc(interval.starts_at), _as_utc(interval.ends_at)]
            for interval in day_free_intervals
            if _as_utc(interval.ends_at) > _as_utc(interval.starts_at)
        ]
    }

    def slots_for_date(plan_day: date) -> list[list[datetime]]:
        if plan_day not in day_slots_cache:
            intervals = free_intervals_loader(db, user_id, plan_day)
            day_slots_cache[plan_day] = [
                [_as_utc(interval.starts_at), _as_utc(interval.ends_at)]
                for interval in intervals
                if _as_utc(interval.ends_at) > _as_utc(interval.starts_at)
            ]
        return day_slots_cache[plan_day]

    proposals: list[RescheduleProposal] = []

    # 1. Propose same-day shifts for conflicted routine occurrences first.
    for (_, _), occ in sorted(
        conflicted_occurrences.items(),
        key=lambda entry: (_as_utc(entry[1].starts_at), entry[1].routine_id),
    ):
        assert occ.ends_at is not None
        occ_start = _as_utc(occ.starts_at)
        occ_end = _as_utc(occ.ends_at)
        duration = occ_end - occ_start
        occ_day_start, _ = local_day_utc_bounds(target_date, user_timezone)
        earliest = now_utc if target_date == local_today else occ_day_start
        slot = _reserve_slot(slots_for_date(target_date), duration, earliest_start=earliest)
        if slot is not None:
            explanation = (
                "Move only this routine occurrence to an open slot on the same day "
                "without altering the recurring routine definition."
            )
        else:
            explanation = (
                "Routine occurrence conflicts with another scheduled block and no "
                "open same-day slot fits its full duration; consider skipping or shortening this occurrence."
            )
        proposals.append(
            RescheduleProposal(
                target_type="routine_occurrence",
                entity_id=occ.id,
                routine_id=occ.routine_id,
                local_date=occ.local_date,
                title=occ.title,
                reason_code="routine_conflict",
                priority="high",
                current_starts_at=occ_start,
                current_ends_at=occ_end,
                proposed_starts_at=slot[0] if slot else None,
                proposed_ends_at=slot[1] if slot else None,
                explanation=explanation,
            )
        )

    # 2. Propose new time blocks / deadlines for overdue, tight, or unscheduled tasks.
    candidate_tasks.sort(
        key=lambda item: (
            PRIORITY_RANK.get(item[0].priority, 3),
            _as_utc(item[0].due_at)
            if item[0].due_at is not None
            else datetime.max.replace(tzinfo=timezone.utc),
            item[0].id,
        )
    )

    for task, reason_code in candidate_tasks:
        sched = scheduled_by_id.get(task.id)
        duration_minutes = (
            sched.duration_minutes
            if sched is not None
            else (
                unscheduled_by_id[task.id].duration_minutes
                if task.id in unscheduled_by_id and unscheduled_by_id[task.id].duration_minutes
                else DEFAULT_OVERDUE_BLOCK_MINUTES
            )
        )
        duration = timedelta(minutes=duration_minutes)

        chosen_slot: tuple[datetime, datetime] | None = None
        for offset in range(max(1, lookahead_days)):
            scan_date = target_date + timedelta(days=offset)
            earliest = now_utc if scan_date == local_today else None
            chosen_slot = _reserve_slot(
                slots_for_date(scan_date),
                duration,
                earliest_start=earliest,
            )
            if chosen_slot is not None:
                break

        current_due = _as_utc(task.due_at) if task.due_at is not None else None
        proposed_due = (
            chosen_slot[1]
            if chosen_slot is not None
            and (reason_code in {"overdue_task", "deadline_risk"} or (current_due and chosen_slot[1] > current_due))
            else current_due
        )

        if chosen_slot is not None:
            explanation = (
                f"Proposed {duration_minutes}-minute free slot in your upcoming schedule"
                + (" with an updated deadline." if proposed_due != current_due else ".")
            )
        else:
            explanation = (
                f"No contiguous {duration_minutes}-minute free slot found within the next "
                f"{lookahead_days} days; consider adjusting availability or splitting the task."
            )

        proposals.append(
            RescheduleProposal(
                target_type="task",
                entity_id=task.id,
                title=task.title,
                reason_code=reason_code,  # type: ignore[arg-type]
                priority=task.priority,
                current_starts_at=sched.starts_at if sched else None,
                current_ends_at=sched.ends_at if sched else None,
                current_due_at=current_due,
                proposed_starts_at=chosen_slot[0] if chosen_slot else None,
                proposed_ends_at=chosen_slot[1] if chosen_slot else None,
                proposed_due_at=proposed_due,
                explanation=explanation,
            )
        )

    return proposals
