from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_aware_datetime(
    value: datetime,
    *,
    field_name: str,
) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include timezone information")
    return value.astimezone(timezone.utc)


def normalize_optional_aware_datetime(
    value: datetime | None,
    *,
    field_name: str,
) -> datetime | None:
    if value is None:
        return None
    return normalize_aware_datetime(value, field_name=field_name)


def normalize_persisted_datetime_for_response(value: datetime) -> datetime:
    """Serialize persisted instants consistently as aware UTC datetimes.

    PostgreSQL returns timezone-aware values for ``DateTime(timezone=True)``.
    SQLite drops timezone metadata, but Ahead writes these values in UTC, so a
    naive value read from the SQLite test database is interpreted as UTC here.
    """
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _local_day_boundary_utc(
    local_date: date,
    user_timezone: ZoneInfo,
    *,
    prefer_later: bool,
) -> datetime:
    local_midnight = datetime.combine(local_date, time.min)
    valid_candidates: list[datetime] = []

    for fold in (0, 1):
        candidate = local_midnight.replace(tzinfo=user_timezone, fold=fold)
        utc_candidate = candidate.astimezone(timezone.utc)
        round_trip = utc_candidate.astimezone(user_timezone).replace(tzinfo=None)
        if round_trip == local_midnight:
            valid_candidates.append(utc_candidate)

    if valid_candidates:
        return max(valid_candidates) if prefer_later else min(valid_candidates)

    reference_utc = local_midnight.replace(tzinfo=timezone.utc)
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


def local_day_utc_bounds(
    local_date: date,
    user_timezone: ZoneInfo,
) -> tuple[datetime, datetime]:
    """Return UTC start/end bounds for a local calendar date.

    Ambiguous start midnight uses the later occurrence; ambiguous end midnight
    uses the earlier occurrence. A nonexistent midnight resolves to the first
    UTC instant whose local date reaches that boundary, matching availability
    window day-boundary behavior.
    """
    day_start_utc = _local_day_boundary_utc(
        local_date,
        user_timezone,
        prefer_later=True,
    )
    day_end_utc = _local_day_boundary_utc(
        local_date + timedelta(days=1),
        user_timezone,
        prefer_later=False,
    )
    return day_start_utc, day_end_utc
