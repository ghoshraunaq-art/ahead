from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.models.context import ContextItem
from app.models.context_links import (
    EventContext,
    ReminderContext,
    TaskContext,
)
from app.models.event import Event
from app.models.reminder import Reminder
from app.models.task import Task


def get_task_context(
    db: Session,
    task: Task,
) -> list[ContextItem]:
    return (
        db.query(ContextItem)
        .join(
            TaskContext,
            TaskContext.context_id == ContextItem.id,
        )
        .filter(
            TaskContext.task_id == task.id,
            ContextItem.user_id == task.user_id,
        )
        .order_by(ContextItem.created_at.desc())
        .all()
    )


def get_event_context(
    db: Session,
    event: Event,
) -> list[ContextItem]:
    return (
        db.query(ContextItem)
        .join(
            EventContext,
            EventContext.context_id == ContextItem.id,
        )
        .filter(
            EventContext.event_id == event.id,
            ContextItem.user_id == event.user_id,
        )
        .order_by(ContextItem.created_at.desc())
        .all()
    )


def get_reminder_context(
    db: Session,
    reminder: Reminder,
) -> list[ContextItem]:
    return (
        db.query(ContextItem)
        .join(
            ReminderContext,
            ReminderContext.context_id == ContextItem.id,
        )
        .filter(
            ReminderContext.reminder_id == reminder.id,
            ContextItem.user_id == reminder.user_id,
        )
        .order_by(ContextItem.created_at.desc())
        .all()
    )


def get_tasks_context(
    db: Session,
    tasks: Sequence[Task],
) -> dict[int, list[ContextItem]]:
    task_ids = {task.id for task in tasks}
    if not task_ids:
        return {}

    rows = (
        db.query(TaskContext.task_id, ContextItem)
        .join(ContextItem, TaskContext.context_id == ContextItem.id)
        .join(Task, Task.id == TaskContext.task_id)
        .filter(
            TaskContext.task_id.in_(task_ids),
            ContextItem.user_id == Task.user_id,
        )
        .order_by(
            TaskContext.task_id.asc(),
            ContextItem.created_at.desc(),
            ContextItem.id.asc(),
        )
        .all()
    )

    contexts: dict[int, list[ContextItem]] = defaultdict(list)
    for task_id, context_item in rows:
        contexts[task_id].append(context_item)
    return dict(contexts)


def get_events_context(
    db: Session,
    events: Sequence[Event],
) -> dict[int, list[ContextItem]]:
    event_ids = {event.id for event in events}
    if not event_ids:
        return {}

    rows = (
        db.query(EventContext.event_id, ContextItem)
        .join(ContextItem, EventContext.context_id == ContextItem.id)
        .join(Event, Event.id == EventContext.event_id)
        .filter(
            EventContext.event_id.in_(event_ids),
            ContextItem.user_id == Event.user_id,
        )
        .order_by(
            EventContext.event_id.asc(),
            ContextItem.created_at.desc(),
            ContextItem.id.asc(),
        )
        .all()
    )

    contexts: dict[int, list[ContextItem]] = defaultdict(list)
    for event_id, context_item in rows:
        contexts[event_id].append(context_item)
    return dict(contexts)


def get_reminders_context(
    db: Session,
    reminders: Sequence[Reminder],
) -> dict[int, list[ContextItem]]:
    reminder_ids = {reminder.id for reminder in reminders}
    if not reminder_ids:
        return {}

    rows = (
        db.query(ReminderContext.reminder_id, ContextItem)
        .join(ContextItem, ReminderContext.context_id == ContextItem.id)
        .join(Reminder, Reminder.id == ReminderContext.reminder_id)
        .filter(
            ReminderContext.reminder_id.in_(reminder_ids),
            ContextItem.user_id == Reminder.user_id,
        )
        .order_by(
            ReminderContext.reminder_id.asc(),
            ContextItem.created_at.desc(),
            ContextItem.id.asc(),
        )
        .all()
    )

    contexts: dict[int, list[ContextItem]] = defaultdict(list)
    for reminder_id, context_item in rows:
        contexts[reminder_id].append(context_item)
    return dict(contexts)