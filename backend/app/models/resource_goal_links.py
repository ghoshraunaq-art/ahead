from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ResourceContext(Base):
    __tablename__ = "resource_contexts"

    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"),
        primary_key=True,
    )
    context_id: Mapped[int] = mapped_column(
        ForeignKey("context_items.id", ondelete="CASCADE"),
        primary_key=True,
    )


class GoalContext(Base):
    __tablename__ = "goal_contexts"

    goal_id: Mapped[int] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    context_id: Mapped[int] = mapped_column(
        ForeignKey("context_items.id", ondelete="CASCADE"),
        primary_key=True,
    )


class GoalTask(Base):
    __tablename__ = "goal_tasks"

    goal_id: Mapped[int] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"),
        primary_key=True,
    )