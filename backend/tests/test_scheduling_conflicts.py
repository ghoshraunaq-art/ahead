from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from app.schemas.daily_planning import PlannedRoutineOccurrence
from app.schemas.planning import PlannedEvent
from app.services.free_availability import FreeTimeInterval
from app.services.scheduling_conflicts import (
    build_reschedule_proposals,
    detect_schedule_conflicts,
)


UTC = timezone.utc
MONDAY = date(2032, 1, 5)


def utc(hour, minute=0, *, day=MONDAY):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def routine_occurrence(routine_id, starts_at, ends_at, *, local_date=MONDAY):
    return PlannedRoutineOccurrence(
        id=None,
        routine_id=routine_id,
        title=f"Routine {routine_id}",
        local_date=local_date,
        starts_at=starts_at,
        ends_at=ends_at,
        status="scheduled",
        timezone="UTC",
        persisted=False,
    )


def free_slot():
    return [FreeTimeInterval(starts_at=utc(8), ends_at=utc(9))]


def proposals_for(occurrences, conflicts):
    return build_reschedule_proposals(
        db=None,
        user_id=1,
        target_date=MONDAY,
        user_timezone=ZoneInfo("UTC"),
        evaluation_time=utc(7),
        tasks=[],
        scheduled_tasks=[],
        unscheduled_tasks=[],
        conflicts=conflicts,
        routine_occurrences=occurrences,
        day_free_intervals=free_slot(),
        free_intervals_loader=lambda *_: free_slot(),
    )


def test_projected_occurrence_proposal_matches_exact_local_date():
    monday = routine_occurrence(7, utc(10), utc(11))
    tuesday = routine_occurrence(
        7,
        utc(10, day=date(2032, 1, 6)),
        utc(11, day=date(2032, 1, 6)),
        local_date=date(2032, 1, 6),
    )
    event = PlannedEvent(
        id=4,
        title="Appointment",
        description=None,
        starts_at=utc(10, 30),
        ends_at=utc(11, 30),
    )
    conflicts = detect_schedule_conflicts(
        events=[event],
        routine_occurrences=[monday],
    )

    proposals = proposals_for([monday, tuesday], conflicts)

    assert len(proposals) == 1
    assert proposals[0].local_date == MONDAY
    assert proposals[0].routine_id == 7


def test_routine_overlap_proposes_shifting_the_later_starting_occurrence():
    earlier = routine_occurrence(1, utc(10), utc(11))
    later = routine_occurrence(2, utc(10, 30), utc(11, 30))
    conflicts = detect_schedule_conflicts(
        events=[],
        routine_occurrences=[earlier, later],
    )

    proposals = proposals_for([earlier, later], conflicts)

    assert len(proposals) == 1
    assert proposals[0].routine_id == 2
    assert proposals[0].current_starts_at == utc(10, 30)
