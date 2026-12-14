from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.errors import internal_server_error
from app.db.dependencies import get_db
from app.models.event import Event
from app.models.reminder import Reminder
from app.models.task import Task
from app.models.user import User
from app.schemas.context_intelligence import ContextIntelligenceResponse
from app.schemas.goal_intelligence import GoalIntelligenceResponse
from app.services.context_intelligence import (
    get_event_context,
    get_reminder_context,
    get_task_context,
)
from app.services.goal_intelligence import build_goal_intelligence


router = APIRouter(
    prefix="/intelligence",
    tags=["intelligence"],
)


@router.get(
    "/goals",
    response_model=GoalIntelligenceResponse,
)
def get_goal_intelligence_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GoalIntelligenceResponse:
    try:
        return build_goal_intelligence(
            db=db,
            user_id=current_user.id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=404,
            detail="User not found",
        ) from exc
    except ValueError as exc:
        raise internal_server_error(
            exc,
            operation="goal_intelligence",
        ) from exc


@router.get(
    "/tasks/{task_id}/context",
    response_model=ContextIntelligenceResponse,
)
def get_task_intelligence(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = (
        db.query(Task)
        .filter(
            Task.id == task_id,
            Task.user_id == current_user.id,
            Task.deleted_at.is_(None),
        )
        .first()
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    context_items = get_task_context(
        db=db,
        task=task,
    )

    return ContextIntelligenceResponse(
        entity_type="task",
        entity_id=task.id,
        context=[
            {
                "id": item.id,
                "context_type": item.context_type,
                "title": item.title,
                "value": item.value,
                "source": item.source,
                "extra_data": item.extra_data,
            }
            for item in context_items
        ],
    )


@router.get(
    "/events/{event_id}/context",
    response_model=ContextIntelligenceResponse,
)
def get_event_intelligence(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    event = (
        db.query(Event)
        .filter(
            Event.id == event_id,
            Event.user_id == current_user.id,
        )
        .first()
    )

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Event not found",
        )

    context_items = get_event_context(
        db=db,
        event=event,
    )

    return ContextIntelligenceResponse(
        entity_type="event",
        entity_id=event.id,
        context=[
            {
                "id": item.id,
                "context_type": item.context_type,
                "title": item.title,
                "value": item.value,
                "source": item.source,
                "extra_data": item.extra_data,
            }
            for item in context_items
        ],
    )


@router.get(
    "/reminders/{reminder_id}/context",
    response_model=ContextIntelligenceResponse,
)
def get_reminder_intelligence(
    reminder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reminder = (
        db.query(Reminder)
        .filter(
            Reminder.id == reminder_id,
            Reminder.user_id == current_user.id,
        )
        .first()
    )

    if reminder is None:
        raise HTTPException(
            status_code=404,
            detail="Reminder not found",
        )

    context_items = get_reminder_context(
        db=db,
        reminder=reminder,
    )

    return ContextIntelligenceResponse(
        entity_type="reminder",
        entity_id=reminder.id,
        context=[
            {
                "id": item.id,
                "context_type": item.context_type,
                "title": item.title,
                "value": item.value,
                "source": item.source,
                "extra_data": item.extra_data,
            }
            for item in context_items
        ],
    )
