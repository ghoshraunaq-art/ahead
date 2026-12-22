from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class ResolvedLocalTime:
    """Result of resolving a local wall-clock date/time in an IANA timezone."""

    utc_datetime: datetime
    was_ambiguous: bool
    was_nonexistent: bool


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


def _first_valid_utc_at_or_after(
    naive_target: datetime,
    user_timezone: ZoneInfo,
) -> datetime:
    reference_utc = naive_target.replace(tzinfo=timezone.utc)
    low = reference_utc - timedelta(days=2)
    high = reference_utc + timedelta(days=2)

    while high - low > timedelta(microseconds=1):
        middle = low + (high - low) / 2
        if middle.astimezone(user_timezone).replace(tzinfo=None) >= naive_target:
            high = middle
        else:
            low = middle

    candidate = high
    if candidate.astimezone(user_timezone).replace(tzinfo=None) < naive_target:
        candidate += timedelta(microseconds=1)
    return candidate


def resolve_local_wall_time(
    local_date: date,
    local_time: time,
    user_timezone: ZoneInfo,
    *,
    nonexistent_policy: Literal["shift_forward", "skip"] = "shift_forward",
    ambiguous_policy: Literal["first", "second"] = "first",
) -> ResolvedLocalTime | None:
    """Resolve a local wall-clock date and time to UTC with explicit DST handling.

    - Ambiguous fall-back times (two valid UTC instants): ``first`` selects the
      earlier occurrence (``fold=0``); ``second`` selects the later occurrence
      (``fold=1``).
    - Nonexistent spring-forward times (wall clock skipped): ``shift_forward``
      resolves to the first valid UTC instant at or after the skipped wall time;
      ``skip`` returns ``None``.
    """
    naive = datetime.combine(local_date, local_time)
    valid_candidates: list[datetime] = []

    for fold in (0, 1):
        candidate = naive.replace(tzinfo=user_timezone, fold=fold)
        utc_candidate = candidate.astimezone(timezone.utc)
        round_trip = utc_candidate.astimezone(user_timezone).replace(tzinfo=None)
        if round_trip == naive:
            valid_candidates.append(utc_candidate)

    if valid_candidates:
        distinct = sorted(set(valid_candidates))
        was_ambiguous = len(distinct) > 1
        chosen = distinct[-1] if ambiguous_policy == "second" else distinct[0]
        return ResolvedLocalTime(
            utc_datetime=chosen,
            was_ambiguous=was_ambiguous,
            was_nonexistent=False,
        )

    if nonexistent_policy == "skip":
        return None

    return ResolvedLocalTime(
        utc_datetime=_first_valid_utc_at_or_after(naive, user_timezone),
        was_ambiguous=False,
        was_nonexistent=True,
    )


def _local_day_boundary_utc(
    local_date: date,
    user_timezone: ZoneInfo,
    *,
    prefer_later: bool,
) -> datetime:
    resolved = resolve_local_wall_time(
        local_date,
        time.min,
        user_timezone,
        nonexistent_policy="shift_forward",
        ambiguous_policy="second" if prefer_later else "first",
    )
    assert resolved is not None
    return resolved.utc_datetime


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
