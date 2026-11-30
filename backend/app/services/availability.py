from datetime import time

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.user_availability import UserAvailabilityWindow


class AvailabilityWindowOverlapError(ValueError):
    pass


class InvalidAvailabilityWindowError(ValueError):
    pass


def validate_availability_window(
    db: Session,
    *,
    user_id: int,
    weekday: int,
    start_time: time,
    end_time: time,
    exclude_window_id: int | None = None,
) -> None:
    """Validate overlap while holding the user's row lock until transaction end.

    Routes must use the same Session for this validation and the subsequent
    insert/update commit. PostgreSQL honors this lock; SQLite ignores FOR UPDATE
    and does not provide equivalent concurrent-write protection.
    """
    if not 0 <= weekday <= 6:
        raise InvalidAvailabilityWindowError("weekday must be between 0 and 6")
    if start_time >= end_time:
        raise InvalidAvailabilityWindowError(
            "start_time must be earlier than end_time"
        )

    user_exists = (
        db.query(User.id)
        .filter(User.id == user_id)
        .with_for_update()
        .first()
    )
    if user_exists is None:
        raise LookupError("Availability user not found")

    existing_windows = db.query(UserAvailabilityWindow).filter(
        UserAvailabilityWindow.user_id == user_id,
        UserAvailabilityWindow.weekday == weekday,
    )
    if exclude_window_id is not None:
        existing_windows = existing_windows.filter(
            UserAvailabilityWindow.id != exclude_window_id
        )

    for existing in existing_windows.all():
        overlaps = (
            start_time < existing.end_time
            and existing.start_time < end_time
        )
        if overlaps:
            raise AvailabilityWindowOverlapError(
                "Availability windows for the same weekday cannot overlap"
            )