from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserProfileFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    about: str | None = Field(default=None, max_length=1000)
    occupation: str | None = Field(default=None, max_length=120)
    primary_goal: str | None = Field(default=None, max_length=250)

    @field_validator("about", "occupation", "primary_goal")
    @classmethod
    def validate_profile_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()
        if not value:
            raise ValueError("Profile values cannot be blank")

        return value


class UserProfileCreate(UserProfileFields):
    pass


class UserProfileUpdate(UserProfileFields):
    pass


class UserProfileResponse(UserProfileFields):
    model_config = ConfigDict(from_attributes=True, extra="forbid")