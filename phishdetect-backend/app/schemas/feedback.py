from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.enums import FeedbackStatus, FeedbackType


class FeedbackCreate(BaseModel):
    scan_id: UUID
    feedback_type: FeedbackType
    comment: str | None = Field(default=None, max_length=2000)

    @field_validator("comment")
    @classmethod
    def valid_comment(cls, value):
        if value is not None:
            try:
                value.encode("utf-8")
            except UnicodeError:
                raise ValueError("Comment must contain valid Unicode text") from None
        if value is not None and "\x00" in value:
            raise ValueError("Comment must not contain null bytes")
        return value.strip() or None if value is not None else None


class FeedbackStatusUpdate(BaseModel):
    status: FeedbackStatus
    resolution_note: str | None = Field(default=None, max_length=2000)

    @field_validator("resolution_note")
    @classmethod
    def valid_note(cls, value):
        return FeedbackCreate.valid_comment(value)


class FeedbackOut(BaseModel):
    id: UUID
    scan_id: UUID
    user_id: UUID
    feedback_type: FeedbackType
    comment: str | None
    status: FeedbackStatus
    resolution_note: str | None
    created_at: datetime
    resolved_at: datetime | None

    model_config = {"from_attributes": True}
