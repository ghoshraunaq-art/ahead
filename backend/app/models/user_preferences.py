from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utc_now
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class UserPreferences(Base):
    __tablename__ = "user_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_preferences_user_id"),
        CheckConstraint(
            "time_format IN ('12h', '24h')",
            name="ck_user_preferences_time_format",
        ),
        CheckConstraint(
            "week_start_day IN ('monday', 'tuesday', 'wednesday', "
            "'thursday', 'friday', 'saturday', 'sunday')",
            name="ck_user_preferences_week_start_day",
        ),
        CheckConstraint(
            "default_reminder_lead_time_minutes BETWEEN 0 AND 10080",
            name="ck_user_preferences_reminder_lead_time",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    time_format: Mapped[str] = mapped_column(
        String(3),
        default="24h",
    )
    week_start_day: Mapped[str] = mapped_column(
        String(9),
        default="monday",
    )
    preferred_locale: Mapped[str] = mapped_column(
        String(35),
        default="en-US",
    )
    default_reminder_lead_time_minutes: Mapped[int] = mapped_column(
        Integer,
        default=15,
    )
    notifications_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped["User"] = relationship(back_populates="preferences")