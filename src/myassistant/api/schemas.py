"""Public API request and response schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class HealthResponse(BaseModel):
    """Minimal health response that does not expose machine details."""

    status: Literal["ok"] = "ok"
    service: str = "akepson"
    version: str


class DiagnosticsResponse(BaseModel):
    """Technical support report that deliberately excludes user and machine secrets."""

    schema_version: Literal[1] = 1
    generated_at: datetime
    app_version: str
    operating_system: Literal["macOS", "Windows", "Linux", "Other"]
    python_version: str
    environment: Literal["development", "test", "production"]
    persistence_mode: Literal["ephemeral", "local"]
    default_model: str
    model_provider_available: bool
    installed_model_count: int | None = Field(default=None, ge=0)


class AvailableModelResponse(BaseModel):
    """Provider-neutral metadata for one locally installed model."""

    name: str
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None


class ModelsResponse(BaseModel):
    """Result returned by the local model catalogue endpoint."""

    models: list[AvailableModelResponse]


class PersistenceSettingsResponse(BaseModel):
    """Active persistence mode without exposing local filesystem paths."""

    persistence_mode: Literal["ephemeral", "local"]
    configuration_source: Literal["saved", "environment", "default"]
    change_requires_restart: Literal[False] = False
    local_history_available: bool


class LocalHistoryDeletionResponse(BaseModel):
    """Result of deleting local history and returning Akepson to ephemeral mode."""

    persistence_mode: Literal["ephemeral"] = "ephemeral"
    configuration_source: Literal["saved"] = "saved"
    conversations_deleted: int = Field(ge=0)
    database_file_removed: bool


class UpdatePersistenceModeRequest(BaseModel):
    """Explicit user choice for local conversation storage."""

    persistence_mode: Literal["ephemeral", "local"]


class MemoryWriteRequest(BaseModel):
    """Memory content and explicit consent required for every write."""

    content: str = Field(min_length=1, max_length=2_000)
    category: Literal["preference", "personal_context", "project", "other"]
    consent_confirmed: Literal[True]

    @field_validator("content")
    @classmethod
    def validate_memory_content(cls, value: str) -> str:
        """Reject whitespace-only entries and normalize surrounding whitespace."""
        normalized = value.strip()
        if not normalized:
            raise ValueError("Memory content cannot be empty.")
        return normalized


class MemoryItemResponse(BaseModel):
    """One user-confirmed memory with visible provenance and consent time."""

    id: UUID
    content: str
    category: Literal["preference", "personal_context", "project", "other"]
    created_at: datetime
    updated_at: datetime
    consented_at: datetime
    provenance: Literal["user_confirmed"]


class MemoryListResponse(BaseModel):
    """Approved memories and whether a separate memory database already exists."""

    memories: list[MemoryItemResponse]
    database_available: bool


class MemoryExportDocument(BaseModel):
    """Versioned export of approved memory items only."""

    format_version: Literal[1] = 1
    exported_at: datetime
    memories: list[MemoryItemResponse]


class MemoryDeletionResponse(BaseModel):
    """Result of purging the independent long-term memory store."""

    memories_deleted: int = Field(ge=0)
    database_file_removed: bool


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
    """Identifier and model assigned to a newly-created ephemeral conversation."""

    id: UUID
    model: str
    created_at: datetime


class ConversationMessageResponse(BaseModel):
    """One completed user or assistant message in a conversation."""

    role: Literal["user", "assistant"]
    content: str


class ConversationSummaryResponse(BaseModel):
    """Metadata shown in the temporary conversation navigation."""

    id: UUID
    title: str
    model: str
    created_at: datetime
    updated_at: datetime
    message_count: int
    is_active: bool


class ConversationListResponse(BaseModel):
    """Newest-first list of conversations held by this API process."""

    conversations: list[ConversationSummaryResponse]


class ConversationDetailResponse(ConversationSummaryResponse):
    """A conversation summary together with its committed message history."""

    messages: list[ConversationMessageResponse]


class RenameConversationRequest(BaseModel):
    """A user-provided title for a temporary conversation."""

    title: str = Field(min_length=1, max_length=80)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        """Trim surrounding whitespace and reject empty titles."""
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Conversation title cannot be empty.")
        return normalized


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


class ConversationExportItem(BaseModel):
    """One conversation included in a portable JSON export."""

    id: UUID
    title: str
    model: str
    created_at: datetime
    updated_at: datetime
    messages: list[ConversationMessageResponse]


class ConversationExportDocument(BaseModel):
    """Versioned export format that excludes system prompts and incomplete turns."""

    format_version: Literal[1] = 1
    exported_at: datetime
    conversations: list[ConversationExportItem]
