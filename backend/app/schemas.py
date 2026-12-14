
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class PasteCreate(BaseModel):
    content: str = Field(
        min_length=1,
        strict=True
    )

    ttl_seconds: int | None = Field(
        default=None,
        ge=1,
        strict=True
    )

    max_views: int | None = Field(
        default=None,
        ge=1,
        le=2_147_483_647,
        strict=True
    )

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Content cannot be empty")

        if "\x00" in value:
            raise ValueError("Content cannot contain null characters")

        return value


class PasteCreateResponse(BaseModel):
    id: str
    url: str


class PasteResponse(BaseModel):
    content: str
    remaining_views: int | None
    expires_at: datetime | None


class HealthResponse(BaseModel):
    ok: bool


class ErrorResponse(BaseModel):
    error: str
