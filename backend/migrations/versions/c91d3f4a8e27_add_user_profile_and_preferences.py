"""add user profile and preferences

Revision ID: c91d3f4a8e27
Revises: 038cef317320
Create Date: 2026-11-30 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c91d3f4a8e27"
down_revision: Union[str, Sequence[str], None] = "038cef317320"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "user_profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("about", sa.Text(), nullable=True),
        sa.Column("occupation", sa.String(length=120), nullable=True),
        sa.Column("primary_goal", sa.String(length=250), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_user_profiles_user_id"),
    )

    op.create_table(
        "user_preferences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("time_format", sa.String(length=3), nullable=False),
        sa.Column("week_start_day", sa.String(length=9), nullable=False),
        sa.Column("preferred_locale", sa.String(length=35), nullable=False),
        sa.Column(
            "default_reminder_lead_time_minutes",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column("notifications_enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "default_reminder_lead_time_minutes BETWEEN 0 AND 10080",
            name="ck_user_preferences_reminder_lead_time",
        ),
        sa.CheckConstraint(
            "time_format IN ('12h', '24h')",
            name="ck_user_preferences_time_format",
        ),
        sa.CheckConstraint(
            "week_start_day IN ('monday', 'tuesday', 'wednesday', "
            "'thursday', 'friday', 'saturday', 'sunday')",
            name="ck_user_preferences_week_start_day",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_user_preferences_user_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("user_preferences")
    op.drop_table("user_profiles")