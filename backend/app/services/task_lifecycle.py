from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.task import Task
from app.models.task_category import TaskCategory
from app.models.task_lifecycle_event import TaskLifecycleEvent
from app.core.time import normalize_persisted_datetime_for_response


def normalize_category_name(value: str) -> str:
    return value.strip().casefold()


def require_owned_category(
    db: Session, *, user_id: int, category_id: int | None,
) -> TaskCategory | None:
    if category_id is None:
        return None
    category = db.query(TaskCategory).filter(
        TaskCategory.id == category_id, TaskCategory.user_id == user_id,
    ).first()
    if category is None:
        raise HTTPException(status_code=404, detail="Task category not found")
    return category


def record_lifecycle_event(
    db: Session,
    *,
    task: Task,
    event_type: str,
    previous_status: str | None = None,
    new_status: str | None = None,
    previous_due_at: datetime | None = None,
    new_due_at: datetime | None = None,
    reason: str | None = None,
    occurred_at: datetime | None = None,
) -> TaskLifecycleEvent:
    event = TaskLifecycleEvent(
        user_id=task.user_id,
        task_id=task.id,
        event_type=event_type,
        previous_status=previous_status,
        new_status=new_status,
        previous_due_at=previous_due_at,
        new_due_at=new_due_at,
        reason=reason.strip() if reason and reason.strip() else None,
        occurred_at=occurred_at or datetime.now(timezone.utc),
    )
    db.add(event)
    return event


def apply_status_transition(
    db: Session,
    *,
    task: Task,
    new_status: str,
    cancellation_reason: str | None = None,
    occurred_at: datetime | None = None,
) -> None:
    if new_status == task.status:
        if new_status == "cancelled" and cancellation_reason is not None:
            task.cancellation_reason = cancellation_reason.strip() or None
        return

    previous_status = task.status
    previous_cancellation_reason = task.cancellation_reason
    timestamp = occurred_at or datetime.now(timezone.utc)
    task.status = new_status
    task.completed_at = timestamp if new_status == "completed" else None
    task.cancelled_at = timestamp if new_status == "cancelled" else None
    task.cancellation_reason = (
        (cancellation_reason.strip() or None)
        if new_status == "cancelled" and cancellation_reason is not None
        else task.cancellation_reason if new_status == "cancelled" else None
    )
    record_lifecycle_event(
        db,
        task=task,
        event_type="status_changed",
        previous_status=previous_status,
        new_status=new_status,
        reason=(
            task.cancellation_reason if new_status == "cancelled"
            else previous_cancellation_reason if previous_status == "cancelled"
            else None
        ),
        occurred_at=timestamp,
    )


def apply_reschedule(
    db: Session,
    *,
    task: Task,
    new_due_at: datetime | None,
    reason: str | None = None,
    occurred_at: datetime | None = None,
) -> bool:
    old_due_at = task.due_at
    same_instant = (
        old_due_at is None and new_due_at is None
    ) or (
        old_due_at is not None and new_due_at is not None
        and normalize_persisted_datetime_for_response(old_due_at)
        == normalize_persisted_datetime_for_response(new_due_at)
    )
    if same_instant:
        return False
    if task.status in {"completed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Completed or cancelled tasks cannot be rescheduled")
    timestamp = occurred_at or datetime.now(timezone.utc)
    if task.original_due_at is None:
        task.original_due_at = old_due_at if old_due_at is not None else new_due_at
    task.due_at = new_due_at
    record_lifecycle_event(
        db,
        task=task,
        event_type="rescheduled",
        previous_due_at=old_due_at,
        new_due_at=new_due_at,
        reason=reason,
        occurred_at=timestamp,
    )
    return True
