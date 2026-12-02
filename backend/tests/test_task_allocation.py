from datetime import date, datetime, timedelta, timezone

import pytest

from app.schemas.task_scheduling import (
    TaskSchedulingResponse,
    TaskSchedulingResult,
    UnmetPrerequisite,
)
from app.services.free_availability import FreeTimeInterval
from app.services.task_allocation import allocate_tasks


UTC = timezone.utc


def utc(hour, minute=0, day=1):
    return datetime(2026, 6, day, hour, minute, tzinfo=UTC)


def interval(start_hour, end_hour, start_minute=0, end_minute=0):
    return FreeTimeInterval(
        starts_at=utc(start_hour, start_minute),
        ends_at=utc(end_hour, end_minute),
    )


def scheduling_task(
    task_id,
    *,
    duration=60,
    status="pending",
    priority="normal",
    urgency="no_deadline",
    unmet=None,
):
    return TaskSchedulingResult(
        id=task_id,
        title=f"Task {task_id}",
        status=status,
        priority=priority,
        urgency_category=urgency,
        blocked=bool(unmet),
        unmet_prerequisites=unmet or [],
        estimated_duration_minutes=duration,
        fits_available_time=None,
        suggested_starts_at=None,
        suggested_ends_at=None,
        scheduling_status="ready" if duration is not None else "duration_unknown",
        reason="Test task",
        goal_associations=[],
    )


def schedule(tasks):
    return TaskSchedulingResponse(
        schedule_date=date(2026, 6, 1),
        timezone="UTC",
        generated_at=utc(8),
        tasks=tasks,
    )


def test_two_tasks_allocated_without_overlap(db=None):
    response = allocate_tasks(
        schedule([
            scheduling_task(1, duration=60),
            scheduling_task(2, duration=60),
        ]),
        [interval(9, 11)],
    )

    assert [item.id for item in response.scheduled_tasks] == [1, 2]
    assert response.scheduled_tasks[0].ends_at == utc(10)
    assert response.scheduled_tasks[1].starts_at == utc(10)


def test_multiple_tasks_consecutive_in_one_interval():
    response = allocate_tasks(
        schedule([
            scheduling_task(1, duration=30),
            scheduling_task(2, duration=45),
            scheduling_task(3, duration=15),
        ]),
        [interval(9, 11)],
    )

    assert [(item.starts_at, item.ends_at) for item in response.scheduled_tasks] == [
        (utc(9), utc(9, 30)),
        (utc(9, 30), utc(10, 15)),
        (utc(10, 15), utc(10, 30)),
    ]


def test_tasks_allocated_across_separate_intervals():
    response = allocate_tasks(
        schedule([
            scheduling_task(1, duration=60),
            scheduling_task(2, duration=60),
        ]),
        [interval(9, 10), interval(11, 12)],
    )

    assert [(item.starts_at, item.ends_at) for item in response.scheduled_tasks] == [
        (utc(9), utc(10)),
        (utc(11), utc(12)),
    ]


def test_task_cannot_fit_remains_unscheduled():
    response = allocate_tasks(
        schedule([scheduling_task(1, duration=120)]),
        [interval(9, 10)],
    )

    assert response.scheduled_tasks == []
    assert response.unscheduled_tasks[0].reason_code == "insufficient_contiguous_time"


def test_lower_ranked_short_task_fits_after_higher_task_cannot():
    response = allocate_tasks(
        schedule([
            scheduling_task(1, duration=90),
            scheduling_task(2, duration=30),
        ]),
        [interval(9, 10)],
    )

    assert [item.id for item in response.scheduled_tasks] == [2]
    assert [item.id for item in response.unscheduled_tasks] == [1]


def test_pending_prerequisite_allocated_before_dependent():
    dependent = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=2, title="Prerequisite", status="pending")],
    )
    prerequisite = scheduling_task(2, duration=30, status="pending")

    response = allocate_tasks(schedule([dependent, prerequisite]), [interval(9, 11)])

    assert [item.id for item in response.scheduled_tasks] == [2, 1]
    assert response.scheduled_tasks[0].ends_at == utc(9, 30)
    assert response.scheduled_tasks[1].starts_at == utc(9, 30)


def test_ranked_independent_task_runs_before_lower_ranked_prerequisite():
    task_a = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=3, title="Task 3", status="pending")],
    )
    task_b = scheduling_task(2, duration=30)
    task_c = scheduling_task(3, duration=30)

    response = allocate_tasks(
        schedule([task_a, task_b, task_c]),
        [interval(9, 11)],
    )

    assert [item.id for item in response.scheduled_tasks] == [2, 3, 1]


def test_failed_prerequisite_blocks_dependent_but_not_independent_task():
    task_a = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=3, title="Task 3", status="pending")],
    )
    task_b = scheduling_task(2, duration=30)
    task_c = scheduling_task(3, duration=120)

    response = allocate_tasks(
        schedule([task_a, task_b, task_c]),
        [interval(9, 11)],
    )

    assert [item.id for item in response.scheduled_tasks] == [2]
    blocked = next(item for item in response.unscheduled_tasks if item.id == 1)
    failed_prerequisite = next(item for item in response.unscheduled_tasks if item.id == 3)
    assert blocked.reason_code == "unresolved_dependencies"
    assert blocked.unresolved_prerequisite_ids == [3]
    assert failed_prerequisite.reason_code == "insufficient_contiguous_time"


def test_cancelled_task_is_never_allocated():
    response = allocate_tasks(
        schedule([
            scheduling_task(1, duration=30, status="cancelled"),
            scheduling_task(2, duration=30),
        ]),
        [interval(9, 10)],
    )

    assert [item.id for item in response.scheduled_tasks] == [2]
    assert all(item.id != 1 for item in response.unscheduled_tasks)


def test_cancelled_prerequisite_in_input_remains_blocking():
    dependent = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=2, title="Cancelled", status="cancelled")],
    )
    cancelled_prerequisite = scheduling_task(2, duration=30, status="cancelled")

    response = allocate_tasks(
        schedule([dependent, cancelled_prerequisite]),
        [interval(9, 11)],
    )

    assert response.scheduled_tasks == []
    assert response.unscheduled_tasks[0].reason_code == "unresolved_dependencies"
    assert response.unscheduled_tasks[0].unresolved_prerequisite_ids == [2]


def test_dependent_remains_blocked_when_prerequisite_duration_is_unknown():
    dependent = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=2, title="Unknown duration", status="pending")],
    )
    prerequisite = scheduling_task(2, duration=None)

    response = allocate_tasks(schedule([dependent, prerequisite]), [interval(9, 11)])
    unscheduled = {item.id: item for item in response.unscheduled_tasks}

    assert unscheduled[2].reason_code == "duration_unknown"
    assert unscheduled[1].reason_code == "unresolved_dependencies"
    assert unscheduled[1].unresolved_prerequisite_ids == [2]


def test_dependent_remains_blocked_when_prerequisite_cannot_fit():
    dependent = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=2, title="Long prerequisite", status="pending")],
    )
    prerequisite = scheduling_task(2, duration=120)
    independent = scheduling_task(3, duration=30)

    response = allocate_tasks(
        schedule([dependent, prerequisite, independent]),
        [interval(9, 10)],
    )
    unscheduled = {item.id: item for item in response.unscheduled_tasks}

    assert [item.id for item in response.scheduled_tasks] == [3]
    assert unscheduled[2].reason_code == "insufficient_contiguous_time"
    assert unscheduled[1].reason_code == "unresolved_dependencies"
    assert unscheduled[1].unresolved_prerequisite_ids == [2]


def test_multiple_dependency_levels_are_allocated_first():
    third = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=2, title="Middle", status="pending")],
    )
    middle = scheduling_task(
        2,
        duration=30,
        unmet=[UnmetPrerequisite(id=3, title="Root", status="pending")],
    )
    root = scheduling_task(3, duration=30)

    response = allocate_tasks(schedule([third, middle, root]), [interval(9, 11)])

    assert [item.id for item in response.scheduled_tasks] == [3, 2, 1]


def test_cancelled_and_unknown_prerequisites_remain_blocking():
    cancelled = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=2, title="Cancelled", status="cancelled")],
    )
    unknown = scheduling_task(
        3,
        duration=30,
        unmet=[UnmetPrerequisite(id=99, title=None, status="unknown")],
    )

    response = allocate_tasks(schedule([cancelled, unknown]), [interval(9, 11)])

    assert {item.id for item in response.unscheduled_tasks} == {1, 3}
    assert all(
        item.reason_code == "unresolved_dependencies"
        for item in response.unscheduled_tasks
    )


def test_unknown_duration_is_unscheduled():
    response = allocate_tasks(
        schedule([scheduling_task(1, duration=None)]),
        [interval(9, 11)],
    )

    assert response.scheduled_tasks == []
    assert response.unscheduled_tasks[0].reason_code == "duration_unknown"


def test_empty_tasks_and_empty_availability():
    empty = allocate_tasks(schedule([]), [interval(9, 11)])
    no_capacity = allocate_tasks(schedule([scheduling_task(1, duration=30)]), [])

    assert empty.scheduled_tasks == []
    assert empty.unscheduled_tasks == []
    assert no_capacity.unscheduled_tasks[0].reason_code == "insufficient_contiguous_time"


def test_cycle_is_dependency_blocked():
    task_one = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=2, title="Two", status="pending")],
    )
    task_two = scheduling_task(
        2,
        duration=30,
        unmet=[UnmetPrerequisite(id=1, title="One", status="pending")],
    )

    response = allocate_tasks(schedule([task_one, task_two]), [interval(9, 11)])

    assert [item.id for item in response.unscheduled_tasks] == [1, 2]
    assert all(
        item.reason_code == "unresolved_dependencies"
        for item in response.unscheduled_tasks
    )


def test_missing_prerequisite_is_dependency_blocked():
    task = scheduling_task(
        1,
        duration=30,
        unmet=[UnmetPrerequisite(id=99, title=None, status="pending")],
    )

    response = allocate_tasks(schedule([task]), [interval(9, 11)])

    assert response.unscheduled_tasks[0].unresolved_prerequisite_ids == [99]


def test_deterministic_order_for_identical_inputs():
    ranked = schedule([
        scheduling_task(1, duration=30, priority="high"),
        scheduling_task(2, duration=30, priority="normal"),
    ])
    intervals = [interval(9, 11), interval(9, 11)]

    first = allocate_tasks(ranked, intervals)
    second = allocate_tasks(ranked, intervals)

    assert first.model_dump() == second.model_dump()


def test_invalid_and_non_positive_intervals_are_defensively_ignored():
    response = allocate_tasks(
        schedule([scheduling_task(1, duration=30)]),
        [
            FreeTimeInterval(starts_at=utc(10), ends_at=utc(9)),
            FreeTimeInterval(starts_at=utc(11), ends_at=utc(11)),
            interval(9, 10),
        ],
    )

    assert [(item.starts_at, item.ends_at) for item in response.scheduled_tasks] == [
        (utc(9), utc(9, 30)),
    ]


def test_naive_interval_datetimes_are_normalized_as_utc():
    naive = FreeTimeInterval(
        starts_at=datetime(2026, 6, 1, 9),
        ends_at=datetime(2026, 6, 1, 10),
    )

    response = allocate_tasks(
        schedule([scheduling_task(1, duration=30)]),
        [naive],
    )

    assert response.scheduled_tasks[0].starts_at == utc(9)
