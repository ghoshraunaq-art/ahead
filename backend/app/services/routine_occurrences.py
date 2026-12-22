
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.time import resolve_local_wall_time


@dataclass(frozen=True)
class RoutineOccurrence:
    routine_id: int
    local_date: date
    starts_at: datetime
    ends_at: datetime | None


@dataclass(frozen=True)
class EffectiveRoutineOccurrence:
    id: int | None
    routine_id: int
    title: str
    local_date: date
    starts_at: datetime
    ends_at: datetime | None
    status: str
    timezone: str
    persisted: bool


def occurrence_matches_date(
    routine,
    target_date: date,
    *,
    default_anchor: date | None = None,
) -> bool:
    """Return whether a routine occurs on the given local calendar date."""

    if not getattr(routine, "is_active", True):
        return False

    start_date = getattr(routine, "start_date", None)
    end_date = getattr(routine, "end_date", None)

    if start_date is not None and target_date < start_date:
        return False

    if end_date is not None and target_date > end_date:
        return False

    rule = (
        getattr(routine, "recurrence_rule", "weekly") or "weekly"
    ).strip().casefold()

    weekdays = set(getattr(routine, "weekdays", []) or [])
    weekday = target_date.weekday()

    if rule == "daily":
        return True

    if rule == "weekdays":
        allowed = (
            weekdays & {0, 1, 2, 3, 4}
            if weekdays
            else {0, 1, 2, 3, 4}
        )
        return weekday in allowed

    if rule == "weekends":
        allowed = (
            weekdays & {5, 6}
            if weekdays
            else {5, 6}
        )
        return weekday in allowed

    # Determine a stable recurrence anchor.
    anchor = start_date or default_anchor

    if anchor is None:
        created_at = getattr(routine, "created_at", None)

        if created_at is not None:
            zone = ZoneInfo(routine.timezone)

            anchor = (
                created_at.astimezone(zone).date()
                if created_at.tzinfo is not None
                else created_at.date()
            )

    # Biweekly recurrence.
    if rule in {"biweekly", "every_2_weeks"}:

        if anchor is None:
            return False

        if weekday not in weekdays:
            return False

        anchor_monday = anchor - timedelta(
            days=anchor.weekday()
        )

        target_monday = target_date - timedelta(
            days=target_date.weekday()
        )

        weeks_between = (
            target_monday - anchor_monday
        ).days // 7

        return (
            weeks_between >= 0
            and weeks_between % 2 == 0
        )

    # Monthly recurrence.
    if rule == "monthly":

        if anchor is None:
            return False

        return target_date.day == anchor.day

    # Weekly recurrence and legacy weekly aliases.
    return weekday in weekdays


def resolve_occurrence_bounds(
    local_date: date,
    start_time: time,
    end_time: time | None,
    zone: ZoneInfo,
) -> tuple[datetime, datetime | None]:
    """Resolve local routine start/end wall times to aware UTC instants.

    - Nonexistent spring-forward local times shift forward to the DST
      transition instant and preserve intended wall-clock duration.
    - Ambiguous fall-back local times choose the first occurrence
      (fold=0).
    """

    resolved_start = resolve_local_wall_time(
        local_date,
        start_time,
        zone,
        nonexistent_policy="shift_forward",
        ambiguous_policy="first",
    )

    assert resolved_start is not None

    starts_at = resolved_start.utc_datetime

    if end_time is None:
        return starts_at, None

    wall_duration = (
        datetime.combine(local_date, end_time)
        - datetime.combine(local_date, start_time)
    )

    if resolved_start.was_nonexistent:
        return starts_at, starts_at + wall_duration

    resolved_end = resolve_local_wall_time(
        local_date,
        end_time,
        zone,
        nonexistent_policy="shift_forward",
        ambiguous_policy="first",
    )

    assert resolved_end is not None

    ends_at = resolved_end.utc_datetime

    if ends_at <= starts_at:
        ends_at = starts_at + wall_duration

    return starts_at, ends_at


def generate_occurrences(
    routine,
    start_date: date,
    end_date: date,
) -> list[RoutineOccurrence]:
    """Generate deterministic UTC occurrences without mutating the routine.

    Local wall-clock times are resolved in the routine timezone for
    each date, handling DST transitions explicitly.
    """

    if end_date < start_date or not routine.is_active:
        return []

    zone = ZoneInfo(routine.timezone)

    first = (
        max(start_date, routine.start_date)
        if routine.start_date
        else start_date
    )

    last = (
        min(end_date, routine.end_date)
        if routine.end_date
        else end_date
    )

    if last < first:
        return []

    occurrences: list[RoutineOccurrence] = []

    seen: set[tuple[int, date]] = set()

    current = first

    while current <= last:

        if (
            occurrence_matches_date(routine, current)
            and (routine.id, current) not in seen
        ):

            starts, ends = resolve_occurrence_bounds(
                current,
                routine.start_time,
                routine.end_time,
                zone,
            )

            occurrences.append(
                RoutineOccurrence(
                    routine.id,
                    current,
                    starts,
                    ends,
                )
            )

            seen.add((routine.id, current))

        current += timedelta(days=1)

    return occurrences


def _as_utc(value: datetime) -> datetime:
    """Normalize a datetime to UTC."""

    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _overlaps_window(
    starts_at: datetime,
    ends_at: datetime | None,
    window_start_utc: datetime,
    window_end_utc: datetime,
) -> bool:
    """Check whether an occurrence overlaps a UTC time window."""

    start_utc = _as_utc(starts_at)

    if ends_at is None:
        return window_start_utc <= start_utc < window_end_utc

    end_utc = _as_utc(ends_at)

    return (
        start_utc < window_end_utc
        and end_utc > window_start_utc
    )


def resolve_effective_occurrences_in_window(
    db: Session,
    user_id: int,
    window_start_utc: datetime,
    window_end_utc: datetime,
) -> list[EffectiveRoutineOccurrence]:
    """Read-only merge of persisted and projected routine occurrences.

    Persisted occurrences take precedence over projected occurrences
    for the same (routine_id, local_date).
    """

    from app.models.routine import Routine

    from app.models.routine_occurrence import (
        RoutineOccurrence as RoutineOccurrenceModel,
    )

    routines = (
        db.query(Routine)
        .filter(Routine.user_id == user_id)
        .order_by(Routine.id.asc())
        .all()
    )

    if not routines:
        return []

    routine_by_id = {
        routine.id: routine
        for routine in routines
    }

    min_local_date = (
        window_start_utc.date() - timedelta(days=1)
    )

    max_local_date = (
        window_end_utc.date() + timedelta(days=1)
    )

    persisted_rows = (
        db.query(RoutineOccurrenceModel)
        .filter(
            RoutineOccurrenceModel.user_id == user_id,
            or_(
                and_(
                    RoutineOccurrenceModel.local_date >= min_local_date,
                    RoutineOccurrenceModel.local_date <= max_local_date,
                ),
                and_(
                    RoutineOccurrenceModel.starts_at < window_end_utc,
                    or_(
                        RoutineOccurrenceModel.ends_at > window_start_utc,
                        and_(
                            RoutineOccurrenceModel.ends_at.is_(None),
                            RoutineOccurrenceModel.starts_at >= window_start_utc,
                        ),
                    ),
                ),
            ),
        )
        .order_by(
            RoutineOccurrenceModel.starts_at.asc(),
            RoutineOccurrenceModel.id.asc(),
        )
        .all()
    )

    persisted_keys: set[tuple[int, date]] = set()

    effective: list[EffectiveRoutineOccurrence] = []

    for row in persisted_rows:

        persisted_keys.add(
            (row.routine_id, row.local_date)
        )

        routine = routine_by_id.get(row.routine_id)

        if routine is None:
            continue

        if _overlaps_window(
            row.starts_at,
            row.ends_at,
            window_start_utc,
            window_end_utc,
        ):

            effective.append(
                EffectiveRoutineOccurrence(
                    id=row.id,
                    routine_id=row.routine_id,
                    title=routine.title,
                    local_date=row.local_date,
                    starts_at=_as_utc(row.starts_at),
                    ends_at=(
                        _as_utc(row.ends_at)
                        if row.ends_at is not None
                        else None
                    ),
                    status=row.status,
                    timezone=routine.timezone,
                    persisted=True,
                )
            )

    for routine in routines:

        if not routine.is_active:
            continue

        for projected in generate_occurrences(
            routine,
            min_local_date,
            max_local_date,
        ):

            if (
                routine.id,
                projected.local_date,
            ) in persisted_keys:
                continue

            if _overlaps_window(
                projected.starts_at,
                projected.ends_at,
                window_start_utc,
                window_end_utc,
            ):

                effective.append(
                    EffectiveRoutineOccurrence(
                        id=None,
                        routine_id=routine.id,
                        title=routine.title,
                        local_date=projected.local_date,
                        starts_at=projected.starts_at,
                        ends_at=projected.ends_at,
                        status="scheduled",
                        timezone=routine.timezone,
                        persisted=False,
                    )
                )

    effective.sort(
        key=lambda item: (
            item.starts_at,
            item.routine_id,
            item.local_date,
        )
    )

    return effective
