from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models.event import Event
from app.models.user import User
from app.models.user_availability import UserAvailabilityWindow


@dataclass(frozen=True)
class FreeTimeInterval:
    starts_at: datetime
    ends_at: datetime


def _as_utc(value: datetime) -> datetime:
    """Normalize event timestamps; legacy naive database values are UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _resolve_local_boundary(
    local_date: date,
    local_time: time,
    user_timezone: ZoneInfo,
    *,
    prefer_later: bool,
) -> datetime | None:
    """Resolve a wall-clock boundary, skipping nonexistent DST times.

    Ambiguous times have two valid fold candidates.  A start uses the later
    UTC occurrence and an end uses the earlier UTC occurrence.
    """
    naive = datetime.combine(local_date, local_time)
    valid_candidates: list[datetime] = []

    for fold in (0, 1):
        candidate = naive.replace(tzinfo=user_timezone, fold=fold)
        utc_candidate = candidate.astimezone(timezone.utc)
        round_trip = utc_candidate.astimezone(user_timezone).replace(tzinfo=None)

        if round_trip == naive:
            valid_candidates.append(utc_candidate)

    if not valid_candidates:
        return None

    if prefer_later:
        return max(valid_candidates)
    return min(valid_candidates)


def _resolve_calendar_boundary(
    local_date: date,
    user_timezone: ZoneInfo,
    *,
    prefer_later: bool,
) -> datetime:
    """Resolve an ambiguous midnight; find the first valid UTC instant if midnight is nonexistent."""
    resolved = _resolve_local_boundary(
        local_date,
        time.min,
        user_timezone,
        prefer_later=prefer_later,
    )
    if resolved is not None:
        return resolved

    target_naive = datetime.combine(local_date, time.min)
    reference_utc = target_naive.replace(tzinfo=timezone.utc)
    low = reference_utc - timedelta(days=2)
    high = reference_utc + timedelta(days=2)

    while high - low > timedelta(microseconds=1):
        middle = low + (high - low) / 2
        if middle.astimezone(user_timezone).date() >= local_date:
            high = middle
        else:
            low = middle

    candidate = high
    if candidate.astimezone(user_timezone).date() < local_date:
        candidate += timedelta(microseconds=1)
    return candidate


def calculate_free_intervals(
    db: Session,
    user_id: int,
    target_date: date,
) -> list[FreeTimeInterval]:
    """Calculate deterministic UTC free-time intervals for a local calendar date."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise LookupError("Availability user not found")

    try:
        user_timezone = ZoneInfo(user.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("The user's configured timezone is invalid") from exc

    day_start_utc = _resolve_calendar_boundary(
        target_date,
        user_timezone,
        prefer_later=True,
    )
    day_end_utc = _resolve_calendar_boundary(
        target_date + timedelta(days=1),
        user_timezone,
        prefer_later=False,
    )

    windows = (
        db.query(UserAvailabilityWindow)
        .filter(
            UserAvailabilityWindow.user_id == user_id,
            UserAvailabilityWindow.weekday == target_date.weekday(),
        )
        .order_by(
            UserAvailabilityWindow.start_time.asc(),
            UserAvailabilityWindow.id.asc(),
        )
        .all()
    )

    available: list[tuple[datetime, datetime]] = []
    for window in windows:
        start_utc = _resolve_local_boundary(
            target_date,
            window.start_time,
            user_timezone,
            prefer_later=True,
        )
        end_utc = _resolve_local_boundary(
            target_date,
            window.end_time,
            user_timezone,
            prefer_later=False,
        )

        if start_utc is None or end_utc is None:
            continue
        if start_utc >= end_utc:
            continue

        available.append((start_utc, end_utc))

    events = (
        db.query(Event)
        .filter(
            Event.user_id == user_id,
            Event.starts_at < day_end_utc,
            or_(
                Event.ends_at > day_start_utc,
                and_(
                    Event.ends_at.is_(None),
                    Event.starts_at >= day_start_utc,
                ),
            ),
        )
        .order_by(Event.starts_at.asc(), Event.id.asc())
        .all()
    )

    busy: list[tuple[datetime, datetime]] = []
    for event in events:
        event_start = _as_utc(event.starts_at)

        if event.ends_at is None:
            # Point events occupy no interval; they do not create a block.
            continue

        event_end = _as_utc(event.ends_at)
        if event_end <= event_start:
            continue

        busy.append((event_start, event_end))

    # Merge busy intervals first so overlapping events cannot duplicate work.
    busy.sort(key=lambda interval: (interval[0], interval[1]))
    merged_busy: list[tuple[datetime, datetime]] = []
    for start, end in busy:
        if not merged_busy:
            merged_busy.append((start, end))
            continue

        previous_start, previous_end = merged_busy[-1]
        if start <= previous_end:
            merged_busy[-1] = (previous_start, max(previous_end, end))
        else:
            merged_busy.append((start, end))

    free: list[tuple[datetime, datetime]] = []
    for availability_start, availability_end in available:
        cursor = availability_start

        for busy_start, busy_end in merged_busy:
            if busy_end <= availability_start:
                continue
            if busy_start >= availability_end:
                break

            if busy_start > cursor:
                free.append((cursor, min(busy_start, availability_end)))

            if busy_end > cursor:
                cursor = max(cursor, busy_end)

            if cursor >= availability_end:
                break

        if cursor < availability_end:
            free.append((cursor, availability_end))

    # Adjacent or overlapping pieces are a single deterministic free interval.
    free.sort(key=lambda interval: (interval[0], interval[1]))
    merged_free: list[tuple[datetime, datetime]] = []
    for start, end in free:
        if not merged_free:
            merged_free.append((start, end))
            continue

        previous_start, previous_end = merged_free[-1]
        if start <= previous_end:
            merged_free[-1] = (previous_start, max(previous_end, end))
        else:
            merged_free.append((start, end))

    return [
        FreeTimeInterval(starts_at=start, ends_at=end)
        for start, end in merged_free
    ]


# Explicit compatibility names for callers that prefer a more descriptive API.
calculate_user_free_intervals = calculate_free_intervals
calculate_availability = calculate_free_intervals
