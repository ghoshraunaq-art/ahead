
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.time import utc_now
from app.db.dependencies import get_db
from app.models.reminder import Reminder
from app.models.reminder_delivery import ReminderDelivery
from app.models.user import User
from app.schemas.reminder import (
    ReminderCreate,
    ReminderDeliveryResponse,
    ReminderResponse,
    ReminderSnooze,
    ReminderUpdate,
)


router = APIRouter(
    prefix="/reminders",
    tags=["reminders"],
)


def _owned_reminder(
    db: Session,
    reminder_id: int,
    user_id: int,
    *,
    for_update: bool = False,
) -> Reminder:
    query = db.query(Reminder).filter(
        Reminder.id == reminder_id,
        Reminder.user_id == user_id,
    )

    if for_update:
        query = query.with_for_update()

    reminder = query.first()

    if reminder is None:
        raise HTTPException(
            status_code=404,
            detail="Reminder not found",
        )

    return reminder


def _supersede_active_deliveries(
    db: Session,
    reminder: Reminder,
    *,
    reason: str,
    now=None,
) -> None:
    """Invalidate queued or processing attempts after a user action."""

    timestamp = now or utc_now()

    active_deliveries = (
        db.query(ReminderDelivery)
        .filter(
            ReminderDelivery.reminder_id == reminder.id,
            ReminderDelivery.status.in_(("queued", "processing")),
        )
        .with_for_update()
        .all()
    )

    for delivery in active_deliveries:
        delivery.status = "failed"
        delivery.finished_at = timestamp
        delivery.error_code = reason
        delivery.error_message = (
            "Delivery invalidated because the reminder changed state."
        )


@router.post("/", response_model=ReminderResponse)
def create_reminder(
    reminder_data: ReminderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reminder = Reminder(
        user_id=current_user.id,
        title=reminder_data.title,
        message=reminder_data.message,
        remind_at=reminder_data.remind_at,
        status=reminder_data.status,
    )

    db.add(reminder)
    db.commit()
    db.refresh(reminder)

    return reminder


@router.get("/", response_model=list[ReminderResponse])
def get_reminders(
    include_archived: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Reminder).filter(
        Reminder.user_id == current_user.id,
    )

    if not include_archived:
        query = query.filter(Reminder.archived_at.is_(None))

    return query.order_by(
        Reminder.remind_at,
        Reminder.id,
    ).all()


@router.get(
    "/inbox",
    response_model=list[ReminderDeliveryResponse],
)
def get_reminder_inbox(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(ReminderDelivery)
        .join(
            Reminder,
            Reminder.id == ReminderDelivery.reminder_id,
        )
        .filter(
            Reminder.user_id == current_user.id,
            Reminder.archived_at.is_(None),
            Reminder.status == "queued",
            ReminderDelivery.channel == "in_app",
            ReminderDelivery.status == "queued",
        )
        .order_by(
            ReminderDelivery.attempted_at,
            ReminderDelivery.id,
        )
        .all()
    )


@router.post(
    "/inbox/{delivery_id}/acknowledge",
    response_model=ReminderDeliveryResponse,
)
def acknowledge_reminder_delivery(
    delivery_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    delivery = (
        db.query(ReminderDelivery)
        .join(
            Reminder,
            Reminder.id == ReminderDelivery.reminder_id,
        )
        .filter(
            ReminderDelivery.id == delivery_id,
            Reminder.user_id == current_user.id,
        )
        .with_for_update()
        .first()
    )

    if delivery is None:
        raise HTTPException(
            status_code=404,
            detail="Reminder delivery not found",
        )

    reminder = delivery.reminder

    if reminder.archived_at is not None:
        raise HTTPException(
            status_code=409,
            detail="This reminder delivery is no longer active",
        )

    if delivery.status == "acknowledged":
        return delivery

    if delivery.status != "queued" or reminder.status != "queued":
        raise HTTPException(
            status_code=409,
            detail="This reminder delivery is no longer active",
        )

    now = utc_now()

    delivery.status = "acknowledged"
    delivery.finished_at = now

    reminder.status = "delivered"
    reminder.delivered_at = now
    reminder.updated_at = now

    db.commit()
    db.refresh(delivery)

    return delivery


@router.get(
    "/{reminder_id}/history",
    response_model=list[ReminderDeliveryResponse],
)
def get_reminder_history(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reminder = _owned_reminder(
        db,
        reminder_id,
        current_user.id,
    )

    return (
        db.query(ReminderDelivery)
        .filter(
            ReminderDelivery.reminder_id == reminder.id,
        )
        .order_by(
            ReminderDelivery.attempted_at,
            ReminderDelivery.id,
        )
        .all()
    )


@router.get(
    "/{reminder_id}",
    response_model=ReminderResponse,
)
def get_reminder(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _owned_reminder(
        db,
        reminder_id,
        current_user.id,
    )


@router.patch(
    "/{reminder_id}",
    response_model=ReminderResponse,
)
def update_reminder(
    reminder_id: int,
    reminder_data: ReminderUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reminder = _owned_reminder(
        db,
        reminder_id,
        current_user.id,
        for_update=True,
    )

    if reminder.archived_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Archived reminders cannot be edited",
        )

    if reminder.status in {
        "completed",
        "dismissed",
        "cancelled",
    }:
        raise HTTPException(
            status_code=409,
            detail="This reminder is no longer active",
        )

    now = utc_now()

    _supersede_active_deliveries(
        db,
        reminder,
        reason="SUPERSEDED_BY_EDIT",
        now=now,
    )

    for field, value in reminder_data.model_dump(
        exclude_unset=True,
    ).items():
        setattr(reminder, field, value)

    if reminder.status in {
        "queued",
        "delivered",
        "failed",
        "retrying",
        "processing",
    }:
        reminder.status = "pending"
        reminder.delivered_at = None
        reminder.claimed_at = None
        reminder.claim_token = None
        reminder.next_attempt_at = None

    reminder.updated_at = now

    db.commit()
    db.refresh(reminder)

    return reminder


@router.post(
    "/{reminder_id}/snooze",
    response_model=ReminderResponse,
)
def snooze_reminder(
    reminder_id: int,
    payload: ReminderSnooze,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reminder = _owned_reminder(
        db,
        reminder_id,
        current_user.id,
        for_update=True,
    )

    if (
        reminder.archived_at is not None
        or reminder.status in {
            "completed",
            "dismissed",
            "cancelled",
        }
    ):
        raise HTTPException(
            status_code=409,
            detail="This reminder cannot be snoozed",
        )

    if (payload.until is None) == (payload.minutes is None):
        raise HTTPException(
            status_code=422,
            detail="Provide exactly one of until or minutes",
        )

    now = utc_now()
    until = payload.until or (
        now + timedelta(minutes=payload.minutes)
    )

    if until <= now:
        raise HTTPException(
            status_code=422,
            detail="Snooze time must be in the future",
        )

    _supersede_active_deliveries(
        db,
        reminder,
        reason="SUPERSEDED_BY_SNOOZE",
        now=now,
    )

    reminder.snoozed_until = until
    reminder.remind_at = until
    reminder.status = "pending"
    reminder.claimed_at = None
    reminder.claim_token = None
    reminder.next_attempt_at = None
    reminder.delivered_at = None
    reminder.updated_at = now

    db.commit()
    db.refresh(reminder)

    return reminder


def _transition(
    db: Session,
    reminder: Reminder,
    status: str,
) -> None:
    if reminder.archived_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Reminder is archived",
        )

    if reminder.status in {
        "completed",
        "dismissed",
        "cancelled",
    }:
        raise HTTPException(
            status_code=409,
            detail="Reminder is already closed",
        )

    now = utc_now()

    _supersede_active_deliveries(
        db,
        reminder,
        reason=f"SUPERSEDED_BY_{status.upper()}",
        now=now,
    )

    reminder.status = status
    reminder.claimed_at = None
    reminder.claim_token = None
    reminder.next_attempt_at = None
    reminder.updated_at = now


@router.post(
    "/{reminder_id}/complete",
    response_model=ReminderResponse,
)
def complete_reminder(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reminder = _owned_reminder(
        db,
        reminder_id,
        current_user.id,
        for_update=True,
    )

    _transition(db, reminder, "completed")

    db.commit()
    db.refresh(reminder)

    return reminder


@router.post(
    "/{reminder_id}/dismiss",
    response_model=ReminderResponse,
)
def dismiss_reminder(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reminder = _owned_reminder(
        db,
        reminder_id,
        current_user.id,
        for_update=True,
    )

    _transition(db, reminder, "dismissed")

    db.commit()
    db.refresh(reminder)

    return reminder


@router.post(
    "/{reminder_id}/archive",
    response_model=ReminderResponse,
)
@router.delete(
    "/{reminder_id}",
    response_model=ReminderResponse,
)
def archive_reminder(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reminder = _owned_reminder(
        db,
        reminder_id,
        current_user.id,
        for_update=True,
    )

    if reminder.archived_at is None:
        now = utc_now()

        _supersede_active_deliveries(
            db,
            reminder,
            reason="SUPERSEDED_BY_ARCHIVE",
            now=now,
        )

        reminder.archived_at = now
        reminder.status = "archived"
        reminder.claimed_at = None
        reminder.claim_token = None
        reminder.next_attempt_at = None
        reminder.updated_at = now

        db.commit()
        db.refresh(reminder)

    return reminder
