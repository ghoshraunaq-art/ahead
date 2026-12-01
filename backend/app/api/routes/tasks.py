from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.task import Task
from app.models.task_dependency import TaskDependency
from app.models.user import User
from app.schemas.task_dependency import (
    TaskDependencyCreate,
    TaskDependencyResponse,
)
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate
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
    task = Task(
        user_id=current_user.id,
        title=task_data.title,
        description=task_data.description,
        status=task_data.status,
        priority=task_data.priority,
        due_at=task_data.due_at,
        estimated_duration_minutes=task_data.estimated_duration_minutes,
    )

    db.add(task)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(task)

    return task


@router.get("/", response_model=list[TaskResponse])
def get_tasks(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(Task)
        .filter(Task.user_id == current_user.id)
        .all()
    )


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
        )
        .first()
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    return task


@router.patch("/{task_id}", response_model=TaskResponse)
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
        )
        .first()
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    update_data = task_data.model_dump(
        exclude_unset=True,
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


@router.delete("/{task_id}")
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
        )
        .first()
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    db.delete(task)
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