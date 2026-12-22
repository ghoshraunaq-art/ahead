
"""add reminder delivery tracking and worker fields

Revision ID: b4c8d2e6f901
Revises: a3b5c7d9e012
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4c8d2e6f901"

down_revision: Union[
    str,
    Sequence[str],
    None,
] = "a3b5c7d9e012"

branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reminders") as batch:
        batch.add_column(
            sa.Column(
                "attempt_count",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )

        batch.add_column(
            sa.Column(
                "claimed_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )

        batch.add_column(
            sa.Column(
                "claim_token",
                sa.String(length=36),
                nullable=True,
            )
        )

        batch.add_column(
            sa.Column(
                "next_attempt_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )

        batch.add_column(
            sa.Column(
                "delivered_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )

        batch.add_column(
            sa.Column(
                "snoozed_until",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )

        batch.add_column(
            sa.Column(
                "archived_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )

        batch.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )

    op.create_table(
        "reminder_deliveries",

        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),

        sa.Column(
            "reminder_id",
            sa.Integer(),
            sa.ForeignKey(
                "reminders.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),

        sa.Column(
            "attempt_number",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "channel",
            sa.String(length=30),
            nullable=False,
        ),

        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
        ),

        sa.Column(
            "claim_token",
            sa.String(length=36),
            nullable=True,
        ),

        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "finished_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "next_retry_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "error_code",
            sa.String(length=80),
            nullable=True,
        ),

        sa.Column(
            "error_message",
            sa.Text(),
            nullable=True,
        ),

        sa.CheckConstraint(
            "attempt_number >= 1",
            name="ck_reminder_delivery_attempt_positive",
        ),

        sa.CheckConstraint(
            "status IN ('processing', 'queued', "
            "'acknowledged', 'failed')",
            name="ck_reminder_delivery_status",
        ),
    )

    op.create_index(
        "ix_reminder_deliveries_reminder_id",
        "reminder_deliveries",
        ["reminder_id"],
    )

    op.create_index(
        "ix_reminder_deliveries_reminder_attempted",
        "reminder_deliveries",
        ["reminder_id", "attempted_at"],
    )

    op.create_index(
        "ix_reminder_deliveries_status_next_retry",
        "reminder_deliveries",
        ["status", "next_retry_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_reminder_deliveries_status_next_retry",
        table_name="reminder_deliveries",
    )

    op.drop_index(
        "ix_reminder_deliveries_reminder_attempted",
        table_name="reminder_deliveries",
    )

    op.drop_index(
        "ix_reminder_deliveries_reminder_id",
        table_name="reminder_deliveries",
    )

    op.drop_table("reminder_deliveries")

    with op.batch_alter_table("reminders") as batch:
        for column in (
            "updated_at",
            "archived_at",
            "snoozed_until",
            "delivered_at",
            "next_attempt_at",
            "claim_token",
            "claimed_at",
            "attempt_count",
        ):
            batch.drop_column(column)
