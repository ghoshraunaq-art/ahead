from dataclasses import dataclass
from datetime import date, datetime, time, timezone, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class RoutineOccurrence:
    routine_id: int
    local_date: date
    starts_at: datetime
    ends_at: datetime | None


def generate_occurrences(routine, start_date: date, end_date: date) -> list[RoutineOccurrence]:
    """Generate deterministic UTC occurrences without mutating the routine.

    Local wall-clock times are resolved in the routine timezone for each date,
    so timezone offset changes are applied independently across DST boundaries.
    """
    if end_date < start_date or not routine.is_active:
        return []
    zone = ZoneInfo(routine.timezone)
    first = max(start_date, routine.start_date) if routine.start_date else start_date
    last = min(end_date, routine.end_date) if routine.end_date else end_date
    if last < first:
        return []
    occurrences: list[RoutineOccurrence] = []
    seen: set[tuple[int, date]] = set()
    current = first
    while current <= last:
        if current.weekday() in routine.weekdays and (routine.id, current) not in seen:
            starts = _localize(current, routine.start_time, zone)
            ends = (
                _localize(current, routine.end_time, zone)
                if routine.end_time is not None else None
            )
            occurrences.append(RoutineOccurrence(routine.id, current, starts, ends))
            seen.add((routine.id, current))
        current += timedelta(days=1)
    return occurrences


def _localize(local_date: date, local_time: time, zone: ZoneInfo) -> datetime:
    return datetime.combine(local_date, local_time).replace(tzinfo=zone).astimezone(timezone.utc)
