"""add task duration dependencies and user availability

Revision ID: b83e91d4c6a2
Revises: e4b7c8a9d013
Create Date: 2026-11-30 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b83e91d4c6a2"
down_revision: Union[str, Sequence[str], None] = "e4b7c8a9d013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.add_column(
            sa.Column("estimated_duration_minutes", sa.Integer(), nullable=True),
        )
        batch_op.create_check_constraint(
            "ck_tasks_estimated_duration_positive",
            "estimated_duration_minutes IS NULL "
            "OR estimated_duration_minutes > 0",
        )
        batch_op.create_unique_constraint(
            "uq_tasks_user_id_id",
            ["user_id", "id"],
        )

    op.create_table(
        "task_dependencies",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("depends_on_task_id", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "task_id <> depends_on_task_id",
            name="ck_task_dependencies_not_self",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name="fk_task_dependencies_user",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "task_id"],
            ["tasks.user_id", "tasks.id"],
            ondelete="CASCADE",
            name="fk_task_dependencies_task_owner",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "depends_on_task_id"],
            ["tasks.user_id", "tasks.id"],
            ondelete="CASCADE",
            name="fk_task_dependencies_prerequisite_owner",
        ),
        sa.PrimaryKeyConstraint(
            "user_id",
            "task_id",
            "depends_on_task_id",
            name="pk_task_dependencies",
        ),
    )
    op.create_index(
        "ix_task_dependencies_user_prerequisite",
        "task_dependencies",
        ["user_id", "depends_on_task_id"],
    )

    op.create_table(
        "user_availability_windows",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.CheckConstraint(
            "weekday BETWEEN 0 AND 6",
            name="ck_user_availability_weekday",
        ),
        sa.CheckConstraint(
            "start_time < end_time",
            name="ck_user_availability_time_range",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "weekday",
            "start_time",
            "end_time",
            name="uq_user_availability_exact_window",
        ),
    )
    op.create_index(
        "ix_user_availability_user_weekday_start",
        "user_availability_windows",
        ["user_id", "weekday", "start_time"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_user_availability_user_weekday_start",
        table_name="user_availability_windows",
    )
    op.drop_table("user_availability_windows")
    op.drop_index(
        "ix_task_dependencies_user_prerequisite",
        table_name="task_dependencies",
    )
    op.drop_table("task_dependencies")
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_constraint(
            "uq_tasks_user_id_id",
            type_="unique",
        )
        batch_op.drop_constraint(
            "ck_tasks_estimated_duration_positive",
            type_="check",
        )
        batch_op.drop_column("estimated_duration_minutes")