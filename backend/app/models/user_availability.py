from datetime import time
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class UserAvailabilityWindow(Base):
    __tablename__ = "user_availability_windows"
    __table_args__ = (
        CheckConstraint(
            "weekday BETWEEN 0 AND 6",
            name="ck_user_availability_weekday",
        ),
        CheckConstraint(
            "start_time < end_time",
            name="ck_user_availability_time_range",
        ),
        UniqueConstraint(
            "user_id",
            "weekday",
            "start_time",
            "end_time",
            name="uq_user_availability_exact_window",
        ),
        Index(
            "ix_user_availability_user_weekday_start",
            "user_id",
            "weekday",
            "start_time",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time(), nullable=False)
    end_time: Mapped[time] = mapped_column(Time(), nullable=False)

    user: Mapped["User"] = relationship(back_populates="availability_windows")