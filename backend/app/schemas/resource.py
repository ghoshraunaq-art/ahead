from typing import Literal

from pydantic import AnyUrl, BaseModel, ConfigDict, Field, field_validator

from app.schemas.types import UTCResponseDateTime


ResourceType = Literal["document", "link", "note", "reference", "other"]


class ResourceCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    resource_type: ResourceType = "other"
    uri: AnyUrl | None = Field(default=None, max_length=2048)
    content: str | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty")
        return value


class ResourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    resource_type: ResourceType | None = None
    uri: AnyUrl | None = Field(default=None, max_length=2048)
    content: str | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("Title cannot be null")
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty")
        return value

    @field_validator("resource_type")
    @classmethod
    def validate_resource_type(
        cls,
        value: ResourceType | None,
    ) -> ResourceType:
        if value is None:
            raise ValueError("Resource type cannot be null")
        return value


class ResourceResponse(BaseModel):
    id: int
    title: str
    description: str | None
    resource_type: str
    uri: str | None
    content: str | None
    created_at: UTCResponseDateTime
    updated_at: UTCResponseDateTime

    model_config = ConfigDict(from_attributes=True)
