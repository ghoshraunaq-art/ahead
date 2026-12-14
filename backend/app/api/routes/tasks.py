from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.task import Task
from app.models.task_category import TaskCategory
from app.models.task_lifecycle_event import TaskLifecycleEvent
from app.models.task_dependency import TaskDependency
from app.models.user import User
from app.schemas.task_dependency import (
    TaskDependencyCreate,
    TaskDependencyResponse,
)
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate
from app.schemas.task_lifecycle import (
    TaskAnalyticsResponse,
    TaskCategoryCreate,
    TaskCategoryResponse,
    TaskCategoryUpdate,
    TaskLifecycleEventResponse,
    TaskRescheduleRequest,
)
from app.services.task_analytics import build_task_analytics
from app.services.task_lifecycle import (
    apply_reschedule,
    apply_status_transition,
    normalize_category_name,
    record_lifecycle_event,
    require_owned_category,
)
from app.services.task_dependencies import (
    CircularTaskDependencyError,
    DuplicateTaskDependencyError,
    SelfDependencyError,
    validate_task_dependency,
)

router = APIRouter(
    prefix="/tasks",
    tags=["tasks"],
)


@router.get(
    "/categories", response_model=list[TaskCategoryResponse],
    summary="List task categories",
    description="Returns only categories owned by the authenticated user.",
)
def list_task_categories(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(TaskCategory).filter(
        TaskCategory.user_id == current_user.id,
    ).order_by(TaskCategory.name, TaskCategory.id).all()


@router.post(
    "/categories", response_model=TaskCategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a task category",
    description="Category names are unique per user after whitespace trimming and case-fold normalization.",
)
def create_task_category(
    category_data: TaskCategoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    category = TaskCategory(
        user_id=current_user.id,
        name=category_data.name,
        normalized_name=normalize_category_name(category_data.name),
    )
    db.add(category)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        if isinstance(exc, IntegrityError):
            raise HTTPException(status_code=409, detail="Task category already exists") from exc
        raise
    db.refresh(category)
    return category


@router.patch(
    "/categories/{category_id}", response_model=TaskCategoryResponse,
    summary="Rename a task category",
)
def update_task_category(
    category_id: int,
    category_data: TaskCategoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    category = db.query(TaskCategory).filter(
        TaskCategory.id == category_id, TaskCategory.user_id == current_user.id,
    ).first()
    if category is None:
        raise HTTPException(status_code=404, detail="Task category not found")
    category.name = category_data.name
    category.normalized_name = normalize_category_name(category_data.name)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        if isinstance(exc, IntegrityError):
            raise HTTPException(status_code=409, detail="Task category already exists") from exc
        raise
    db.refresh(category)
    return category


@router.delete(
    "/categories/{category_id}",
    summary="Delete an unused task category",
    description="Returns 409 while tasks still reference the category.",
)
def delete_task_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    category = db.query(TaskCategory).filter(
        TaskCategory.id == category_id, TaskCategory.user_id == current_user.id,
    ).first()
    if category is None:
        raise HTTPException(status_code=404, detail="Task category not found")
    if db.query(Task.id).filter(Task.user_id == current_user.id, Task.category_id == category_id).first():
        raise HTTPException(status_code=409, detail="Reassign tasks before deleting this category")
    db.delete(category)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"message": "Task category deleted successfully"}


@router.get(
    "/analytics", response_model=TaskAnalyticsResponse,
    summary="Get task progress analytics",
    description=(
        "Returns current user-scoped counts and lifecycle history grouped by the "
        "authenticated user's timezone. Completion percentage is completed divided "
        "by non-deleted tasks excluding cancelled. Historical completion buckets "
        "include only completion events recorded after lifecycle tracking began."
    ),
)
def get_task_analytics(
    granularity: str = Query(default="weekly", pattern="^(weekly|monthly)$"),
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return build_task_analytics(
        db, user=current_user, granularity=granularity,
        start_date=start_date, end_date=end_date,
    )


@router.get(
    "/{task_id}/history", response_model=list[TaskLifecycleEventResponse],
    summary="Get task lifecycle history",
    description="Returns status, deadline and soft-deletion events for an owned task, including a soft-deleted task.",
)
def get_task_history(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(Task.id).filter(
        Task.id == task_id, Task.user_id == current_user.id,
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return db.query(TaskLifecycleEvent).filter(
        TaskLifecycleEvent.task_id == task_id,
        TaskLifecycleEvent.user_id == current_user.id,
    ).order_by(TaskLifecycleEvent.occurred_at, TaskLifecycleEvent.id).all()


@router.post(
    "/{task_id}/reschedule", response_model=TaskResponse,
    summary="Reschedule a task",
    description="Records a changed deadline and optional reason. The frontend must obtain user confirmation before calling this operation.",
)
def reschedule_task(
    task_id: int,
    request: TaskRescheduleRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(Task).filter(
        Task.id == task_id,
        Task.user_id == current_user.id,
        Task.deleted_at.is_(None),
    ).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    apply_reschedule(db, task=task, new_due_at=request.due_at, reason=request.reason)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(task)
    return task


def _is_duplicate_dependency_error(exc: IntegrityError) -> bool:
    constraint_name = getattr(
        getattr(exc.orig, "diag", None),
        "constraint_name",
        None,
    )
    if constraint_name == "pk_task_dependencies":
        return True

    message = str(exc.orig)
    return (
        "UNIQUE constraint failed" in message
        and "task_dependencies.user_id" in message
        and "task_dependencies.task_id" in message
        and "task_dependencies.depends_on_task_id" in message
    )


@router.post("/", response_model=TaskResponse)
def create_task(
    task_data: TaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_owned_category(db, user_id=current_user.id, category_id=task_data.category_id)
    timestamp = datetime.now(timezone.utc)
    task = Task(
        user_id=current_user.id,
        title=task_data.title,
        description=task_data.description,
        status=task_data.status,
        priority=task_data.priority,
        due_at=task_data.due_at,
        estimated_duration_minutes=task_data.estimated_duration_minutes,
        category_id=task_data.category_id,
        original_due_at=task_data.due_at,
        completed_at=timestamp if task_data.status == "completed" else None,
        cancelled_at=timestamp if task_data.status == "cancelled" else None,
    )

    db.add(task)
    try:
        db.flush()
        if task_data.status in {"completed", "cancelled"}:
            record_lifecycle_event(
                db,
                task=task,
                event_type="status_changed",
                previous_status="pending",
                new_status=task_data.status,
                occurred_at=timestamp,
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(task)

    return task


@router.get("/", response_model=list[TaskResponse])
def get_tasks(
    include_deleted: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Task).filter(Task.user_id == current_user.id)
    if not include_deleted:
        query = query.filter(Task.deleted_at.is_(None))
    return query.order_by(Task.created_at.desc(), Task.id.desc()).all()


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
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

    return task


@router.patch(
    "/{task_id}", response_model=TaskResponse,
    summary="Update an owned task",
    description="Status transitions are timestamped; an actual due-date change records lifecycle history.",
)
def update_task(
    task_id: int,
    task_data: TaskUpdate,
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

    update_data = task_data.model_dump(exclude_unset=True)
    new_status = update_data.pop("status", None)
    new_due_at = update_data.pop("due_at", task.due_at)
    reschedule_reason = update_data.pop("reschedule_reason", None)
    cancellation_reason = update_data.pop("cancellation_reason", None)
    if "status" in task_data.model_fields_set:
        if new_status is None:
            raise HTTPException(status_code=422, detail="Status cannot be null")
        if cancellation_reason is not None and new_status != "cancelled":
            raise HTTPException(status_code=422, detail="Cancellation reason requires cancelled status")
        apply_status_transition(
            db, task=task, new_status=new_status,
            cancellation_reason=cancellation_reason,
        )
    elif cancellation_reason is not None:
        raise HTTPException(status_code=422, detail="Cancellation reason requires cancelled status")
    if "due_at" in task_data.model_fields_set:
        apply_reschedule(db, task=task, new_due_at=new_due_at, reason=reschedule_reason)
    elif reschedule_reason is not None:
        raise HTTPException(status_code=422, detail="Reschedule reason requires a due_at change")
    if "category_id" in update_data:
        require_owned_category(
            db, user_id=current_user.id, category_id=update_data["category_id"],
        )
    for field, value in update_data.items():
        setattr(task, field, value)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(task)

    return task


@router.delete(
    "/{task_id}",
    summary="Remove a task from task lists",
    description="Soft-deletes the owned task so its lifecycle history and analytics remain available. Remove task dependencies first.",
)
def delete_task(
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

    if db.query(TaskDependency).filter(
        TaskDependency.user_id == current_user.id,
        (TaskDependency.task_id == task_id) | (TaskDependency.depends_on_task_id == task_id),
    ).first():
        raise HTTPException(status_code=409, detail="Remove task dependencies before deleting this task")
    task.deleted_at = datetime.now(timezone.utc)
    record_lifecycle_event(
        db, task=task, event_type="deleted", previous_status=task.status,
        new_status=task.status, reason="Task deleted by user",
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Task deleted successfully",
    }


@router.post(
    "/{task_id}/dependencies",
    response_model=TaskDependencyResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task_dependency(
    task_id: int,
    dependency_data: TaskDependencyCreate,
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
        raise HTTPException(status_code=404, detail="Task not found")

    prerequisite = (
        db.query(Task)
        .filter(
            Task.id == dependency_data.depends_on_task_id,
            Task.user_id == current_user.id,
            Task.deleted_at.is_(None),
        )
        .first()
    )
    if prerequisite is None:
        raise HTTPException(status_code=404, detail="Prerequisite task not found")

    try:
        validate_task_dependency(
            db,
            user_id=current_user.id,
            task_id=task_id,
            depends_on_task_id=prerequisite.id,
        )
        dependency = TaskDependency(
            user_id=current_user.id,
            task_id=task_id,
            depends_on_task_id=prerequisite.id,
        )
        db.add(dependency)
        db.commit()
    except SelfDependencyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except DuplicateTaskDependencyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Task dependency already exists",
        ) from exc
    except CircularTaskDependencyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        if _is_duplicate_dependency_error(exc):
            raise HTTPException(
                status_code=409,
                detail="Task dependency already exists",
            ) from exc
        raise
    except Exception:
        db.rollback()
        raise

    return dependency


@router.get(
    "/{task_id}/dependencies",
    response_model=list[TaskDependencyResponse],
)
def get_task_dependencies(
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
        raise HTTPException(status_code=404, detail="Task not found")

    return (
        db.query(TaskDependency)
        .filter(
            TaskDependency.user_id == current_user.id,
            TaskDependency.task_id == task_id,
        )
        .order_by(TaskDependency.depends_on_task_id.asc())
        .all()
    )


@router.delete(
    "/{task_id}/dependencies/{depends_on_task_id}",
)
def delete_task_dependency(
    task_id: int,
    depends_on_task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = (
        db.query(Task)
        .filter(
            Task.id == task_id,
            Task.user_id == current_user.id,
        )
        .first()
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    prerequisite = (
        db.query(Task)
        .filter(
            Task.id == depends_on_task_id,
            Task.user_id == current_user.id,
            Task.deleted_at.is_(None),
        )
        .first()
    )
    if prerequisite is None:
        raise HTTPException(status_code=404, detail="Prerequisite task not found")

    dependency = (
        db.query(TaskDependency)
        .filter(
            TaskDependency.user_id == current_user.id,
            TaskDependency.task_id == task_id,
            TaskDependency.depends_on_task_id == depends_on_task_id,
        )
        .first()
    )
    if dependency is None:
        raise HTTPException(status_code=404, detail="Task dependency not found")

    db.delete(dependency)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"message": "Task dependency deleted successfully"}
