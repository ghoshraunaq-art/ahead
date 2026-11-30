from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TimeFormat = Literal["12h", "24h"]
WeekStartDay = Literal[
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


class UserPreferencesFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time_format: TimeFormat = "24h"
    week_start_day: WeekStartDay = "monday"
    preferred_locale: str = Field(
        default="en-US",
        min_length=2,
        max_length=35,
        pattern=r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$",
    )
    default_reminder_lead_time_minutes: int = Field(
        default=15,
        ge=0,
        le=10080,
    )
    notifications_enabled: bool = True


class UserPreferencesCreate(UserPreferencesFields):
    pass


class UserPreferencesUpdate(UserPreferencesFields):
    pass


class UserPreferencesResponse(UserPreferencesFields):
    model_config = ConfigDict(from_attributes=True, extra="forbid")