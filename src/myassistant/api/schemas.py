"""Public API request and response schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class HealthResponse(BaseModel):
    """Minimal health response that does not expose machine details."""

    status: Literal["ok"] = "ok"
    service: str = "myassistantbot"
    version: str


class AvailableModelResponse(BaseModel):
    """Provider-neutral metadata for one locally installed model."""

    name: str
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None


class ModelsResponse(BaseModel):
    """Result returned by the local model catalogue endpoint."""

    models: list[AvailableModelResponse]


class CreateConversationRequest(BaseModel):
    """Optional model selection for a new ephemeral conversation."""

    model: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("model")
    @classmethod
    def validate_model(cls, value: str | None) -> str | None:
        """Reject whitespace-only names and trim accidental surrounding spaces."""
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Model name cannot be empty.")
        return normalized


class ConversationResponse(BaseModel):
    """Identifier and model assigned to a newly-created conversation."""

    id: UUID
    model: str
    created_at: datetime


class MessageRequest(BaseModel):
    """A user message submitted to an in-memory conversation."""

    content: str = Field(min_length=1, max_length=32_000)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        """Reject whitespace-only messages without altering user text."""
        if not value.strip():
            raise ValueError("Message content cannot be empty.")
        return value
