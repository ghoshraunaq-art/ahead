"""add user task categories and lifecycle history

Revision ID: d7f6b8c102aa
Revises: b83e91d4c6a2
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7f6b8c102aa"
down_revision: Union[str, Sequence[str], None] = "b83e91d4c6a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_categories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("normalized_name", sa.String(length=240), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "id", name="uq_task_categories_user_id_id"),
        sa.UniqueConstraint("user_id", "normalized_name", name="uq_task_categories_user_name"),
    )
    op.create_index("ix_task_categories_user_id", "task_categories", ["user_id"])

    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("category_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("original_due_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("cancellation_reason", sa.Text(), nullable=True))
        batch.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key(
            "fk_tasks_category_owner",
            "task_categories",
            ["user_id", "category_id"],
            ["user_id", "id"],
        )
    op.create_table(
        "task_lifecycle_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("previous_status", sa.String(length=30), nullable=True),
        sa.Column("new_status", sa.String(length=30), nullable=True),
        sa.Column("previous_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('status_changed', 'rescheduled', 'deleted')",
            name="ck_task_lifecycle_event_type",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "task_id"], ["tasks.user_id", "tasks.id"],
            ondelete="CASCADE", name="fk_task_lifecycle_task_owner",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_task_lifecycle_user_occurred", "task_lifecycle_events", ["user_id", "occurred_at"],
    )
    op.create_index(
        "ix_task_lifecycle_user_task_occurred", "task_lifecycle_events",
        ["user_id", "task_id", "occurred_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_task_lifecycle_user_task_occurred", table_name="task_lifecycle_events")
    op.drop_index("ix_task_lifecycle_user_occurred", table_name="task_lifecycle_events")
    op.drop_table("task_lifecycle_events")
    with op.batch_alter_table("tasks") as batch:
        batch.drop_constraint("fk_tasks_category_owner", type_="foreignkey")
        batch.drop_column("deleted_at")
        batch.drop_column("cancellation_reason")
        batch.drop_column("cancelled_at")
        batch.drop_column("completed_at")
        batch.drop_column("original_due_at")
        batch.drop_column("category_id")
    op.drop_index("ix_task_categories_user_id", table_name="task_categories")
    op.drop_table("task_categories")
