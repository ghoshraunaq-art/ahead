from collections import defaultdict, deque

from sqlalchemy.orm import Session

from app.models.task_dependency import TaskDependency
from app.models.user import User


class TaskDependencyValidationError(ValueError):
    pass


class SelfDependencyError(TaskDependencyValidationError):
    pass


class DuplicateTaskDependencyError(TaskDependencyValidationError):
    pass


class CircularTaskDependencyError(TaskDependencyValidationError):
    pass


def validate_task_dependency(
    db: Session,
    *,
    user_id: int,
    task_id: int,
    depends_on_task_id: int,
) -> None:
    """Validate an edge from a dependent task to its prerequisite.

    Locking the owner's existing User row serializes graph writes in PostgreSQL.
    Call this and insert/commit using the same Session so the lock remains held
    through the transaction. SQLite ignores SELECT FOR UPDATE and does not
    provide this concurrency guarantee.
    """
    user = (
        db.query(User.id)
        .filter(User.id == user_id)
        .with_for_update()
        .first()
    )
    if user is None:
        raise LookupError("Dependency user not found")

    if task_id == depends_on_task_id:
        raise SelfDependencyError("A task cannot depend on itself")

    edges = (
        db.query(TaskDependency.task_id, TaskDependency.depends_on_task_id)
        .filter(TaskDependency.user_id == user_id)
        .all()
    )

    prerequisites_by_task: dict[int, list[int]] = defaultdict(list)
    existing_edges: set[tuple[int, int]] = set()
    for dependent_id, prerequisite_id in edges:
        prerequisites_by_task[dependent_id].append(prerequisite_id)
        existing_edges.add((dependent_id, prerequisite_id))

    if (task_id, depends_on_task_id) in existing_edges:
        raise DuplicateTaskDependencyError("Task dependency already exists")

    # A new task -> prerequisite edge cycles only if that prerequisite already
    # reaches the task by following dependent -> prerequisite edges.
    pending = deque([depends_on_task_id])
    visited: set[int] = set()
    while pending:
        current_task_id = pending.popleft()
        if current_task_id == task_id:
            raise CircularTaskDependencyError(
                "Task dependency would create a circular dependency"
            )
        if current_task_id in visited:
            continue
        visited.add(current_task_id)
        pending.extend(prerequisites_by_task.get(current_task_id, ()))
