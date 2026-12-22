
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utc_now
from app.db.base import Base


class ReminderDelivery(Base):
    __tablename__ = "reminder_deliveries"

    __table_args__ = (
        Index(
            "ix_reminder_deliveries_reminder_attempted",
            "reminder_id",
            "attempted_at",
        ),
        Index(
            "ix_reminder_deliveries_status_next_retry",
            "status",
            "next_retry_at",
        ),
        CheckConstraint(
            "attempt_number >= 1",
            name="ck_reminder_delivery_attempt_positive",
        ),
        CheckConstraint(
            "status IN ('processing', 'queued', 'acknowledged', 'failed')",
            name="ck_reminder_delivery_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    reminder_id: Mapped[int] = mapped_column(
        ForeignKey("reminders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    channel: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="in_app",
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    claim_token: Mapped[str | None] = mapped_column(
        String(36),
        nullable=True,
    )

    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    error_code: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    reminder: Mapped["Reminder"] = relationship(
        back_populates="deliveries",
    )
