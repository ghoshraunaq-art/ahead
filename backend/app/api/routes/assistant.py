from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.event import Event
from app.models.task import Task
from app.models.user import User
from app.models.routine import Routine
from app.schemas.assistant import (
    AssistantConfirmRequest,
    AssistantConfirmResponse,
    AssistantConversationResponse,
    AssistantDraftEditRequest,
    AssistantDraftResponse,
    AssistantIntakeRequest,
)
from app.schemas.task import TaskResponse
from app.schemas.event import EventResponse
from app.services.assistant_intake import build_assistant_draft
from app.services.assistant_conversations import conversation_store
from app.services.task_lifecycle import require_owned_category


router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/conversations", response_model=AssistantConversationResponse)
def create_conversation(
    current_user: User = Depends(get_current_user),
) -> AssistantConversationResponse:
    return AssistantConversationResponse(
        conversation_id=conversation_store.create(current_user.id),
        owner_id=current_user.id,
    )


@router.post("/intake", response_model=AssistantDraftResponse)
def intake(
    request: AssistantIntakeRequest,
    current_user: User = Depends(get_current_user),
) -> AssistantDraftResponse:
    conversation_id = request.conversation_id or conversation_store.create(current_user.id)
    conversation = conversation_store.require(conversation_id, current_user.id)
    conversation.messages.append(request.message)
    draft = build_assistant_draft(" ".join(conversation.messages))
    draft.conversation_id = conversation_id
    conversation.draft = draft
    return draft


@router.patch(
    "/conversations/{conversation_id}/draft",
    response_model=AssistantDraftResponse,
)
def edit_draft(
    conversation_id: str,
    request: AssistantDraftEditRequest,
    current_user: User = Depends(get_current_user),
) -> AssistantDraftResponse:
    conversation = conversation_store.require(conversation_id, current_user.id)
    if conversation.draft is None:
        raise HTTPException(status_code=404, detail="Assistant draft not found")
    conversation.draft = AssistantDraftResponse(
        conversation_id=conversation_id,
        items=request.items,
        clarifications=[
            item.clarification for item in request.items
            if item.clarification is not None
        ],
        requires_confirmation=True,
    )
    return conversation.draft


@router.post(
    "/confirm",
    response_model=AssistantConfirmResponse,
    status_code=status.HTTP_201_CREATED,
)
def confirm(
    request: AssistantConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssistantConfirmResponse:
    if not request.confirmed:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation is required before saving assistant items",
        )

    if request.conversation_id:
        conversation_store.require(request.conversation_id, current_user.id)

    tasks: list[Task] = []
    for item in request.items:
        require_owned_category(
            db, user_id=current_user.id, category_id=item.category_id,
        )
        tasks.append(
            Task(
                user_id=current_user.id,
                title=item.title,
                description=item.description,
                status=item.status,
                priority=item.priority,
                due_at=item.due_at,
                estimated_duration_minutes=item.estimated_duration_minutes,
                category_id=item.category_id,
                original_due_at=item.due_at,
            )
        )
    events = [
        Event(
            user_id=current_user.id,
            title=item.title,
            description=item.description,
            starts_at=item.starts_at,
            ends_at=item.ends_at,
        )
        for item in request.events
    ]
    routines: list[Routine] = []
    for item in request.routines:
        duplicate = db.query(Routine).filter(
            Routine.user_id == current_user.id,
            Routine.title == item.title,
            Routine.recurrence_rule == item.recurrence_rule,
            Routine.weekdays == item.weekdays,
            Routine.start_time == item.start_time,
        ).first()
        if duplicate is None:
            routines.append(Routine(user_id=current_user.id, **item.model_dump()))
    db.add_all(tasks + events + routines)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    for task in tasks:
        db.refresh(task)
    for event in events:
        db.refresh(event)
    for routine in routines:
        db.refresh(routine)
    return AssistantConfirmResponse(
        created_tasks=[TaskResponse.model_validate(task) for task in tasks],
        created_events=[EventResponse.model_validate(event) for event in events],
        created_routines=routines,
    )
