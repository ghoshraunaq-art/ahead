from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.context import ContextItem
from app.models.goal import Goal
from app.models.resource_goal_links import GoalContext, GoalTask
from app.models.task import Task
from app.models.user import User
from app.schemas.context import ContextResponse
from app.schemas.goal import GoalCreate, GoalResponse, GoalUpdate
from app.schemas.task import TaskResponse


router = APIRouter(
    prefix="/goals",
    tags=["goals"],
)


@router.post("/", response_model=GoalResponse, status_code=201)
def create_goal(
    goal_data: GoalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = Goal(user_id=current_user.id, **goal_data.model_dump())
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


@router.get("/", response_model=list[GoalResponse])
def get_goals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(Goal)
        .filter(Goal.user_id == current_user.id)
        .order_by(Goal.created_at.desc())
        .all()
    )


@router.get("/{goal_id}", response_model=GoalResponse)
def get_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return goal


@router.patch("/{goal_id}", response_model=GoalResponse)
def update_goal(
    goal_id: int,
    goal_data: GoalUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    for field, value in goal_data.model_dump(exclude_unset=True).items():
        setattr(goal, field, value)

    db.commit()
    db.refresh(goal)
    return goal


@router.delete("/{goal_id}")
def delete_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    db.delete(goal)
    db.commit()
    return {"message": "Goal deleted successfully"}


@router.post(
    "/{goal_id}/context/{context_id}",
    response_model=ContextResponse,
)
def attach_context_to_goal(
    goal_id: int,
    context_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    context_item = (
        db.query(ContextItem)
        .filter(
            ContextItem.id == context_id,
            ContextItem.user_id == current_user.id,
        )
        .first()
    )
    if context_item is None:
        raise HTTPException(status_code=404, detail="Context item not found")

    db.add(GoalContext(goal_id=goal_id, context_id=context_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Context is already attached to this goal",
        ) from exc
    return context_item


@router.get(
    "/{goal_id}/context",
    response_model=list[ContextResponse],
)
def get_goal_context(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    return (
        db.query(ContextItem)
        .join(GoalContext, GoalContext.context_id == ContextItem.id)
        .filter(
            GoalContext.goal_id == goal_id,
            ContextItem.user_id == current_user.id,
        )
        .order_by(ContextItem.created_at.desc())
        .all()
    )


@router.delete("/{goal_id}/context/{context_id}")
def detach_context_from_goal(
    goal_id: int,
    context_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    context_item = (
        db.query(ContextItem)
        .filter(
            ContextItem.id == context_id,
            ContextItem.user_id == current_user.id,
        )
        .first()
    )
    if context_item is None:
        raise HTTPException(status_code=404, detail="Context item not found")

    link = (
        db.query(GoalContext)
        .filter(
            GoalContext.goal_id == goal_id,
            GoalContext.context_id == context_id,
        )
        .first()
    )
    if link is None:
        raise HTTPException(
            status_code=404,
            detail="Context is not attached to this goal",
        )

    db.delete(link)
    db.commit()
    return {"message": "Context detached from goal successfully"}


@router.post(
    "/{goal_id}/tasks/{task_id}",
    response_model=TaskResponse,
)
def attach_task_to_goal(
    goal_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    task = (
        db.query(Task)
        .filter(Task.id == task_id, Task.user_id == current_user.id, Task.deleted_at.is_(None))
        .first()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    db.add(GoalTask(goal_id=goal_id, task_id=task_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Task is already attached to this goal",
        ) from exc
    return task


@router.get("/{goal_id}/tasks", response_model=list[TaskResponse])
def get_goal_tasks(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    return (
        db.query(Task)
        .join(GoalTask, GoalTask.task_id == Task.id)
        .filter(
            GoalTask.goal_id == goal_id,
            Task.user_id == current_user.id,
            Task.deleted_at.is_(None),
        )
        .order_by(Task.id.asc())
        .all()
    )


@router.delete("/{goal_id}/tasks/{task_id}")
def detach_task_from_goal(
    goal_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    goal = (
        db.query(Goal)
        .filter(Goal.id == goal_id, Goal.user_id == current_user.id)
        .first()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    task = (
        db.query(Task)
        .filter(Task.id == task_id, Task.user_id == current_user.id, Task.deleted_at.is_(None))
        .first()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    link = (
        db.query(GoalTask)
        .filter(GoalTask.goal_id == goal_id, GoalTask.task_id == task_id)
        .first()
    )
    if link is None:
        raise HTTPException(
            status_code=404,
            detail="Task is not attached to this goal",
        )

    db.delete(link)
    db.commit()
    return {"message": "Task detached from goal successfully"}
