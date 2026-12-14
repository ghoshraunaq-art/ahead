"""add persisted routine occurrences

Revision ID: a3b5c7d9e012
Revises: f2a4c6d8e901
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a3b5c7d9e012"
down_revision: Union[str, Sequence[str], None] = "f2a4c6d8e901"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "routine_occurrences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("routine_id", sa.Integer(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["routine_id"], ["routines.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("routine_id", "local_date", name="uq_routine_occurrence_day"),
        sa.CheckConstraint(
            "status IN ('scheduled', 'completed', 'skipped', 'cancelled')",
            name="ck_routine_occurrence_status",
        ),
    )
    op.create_index("ix_routine_occurrences_user_id", "routine_occurrences", ["user_id"])
    op.create_index("ix_routine_occurrences_routine_id", "routine_occurrences", ["routine_id"])
    op.create_index("ix_routine_occurrences_user_starts", "routine_occurrences", ["user_id", "starts_at"])


def downgrade() -> None:
    op.drop_index("ix_routine_occurrences_user_starts", table_name="routine_occurrences")
    op.drop_index("ix_routine_occurrences_routine_id", table_name="routine_occurrences")
    op.drop_index("ix_routine_occurrences_user_id", table_name="routine_occurrences")
    op.drop_table("routine_occurrences")
