"""Lifecycle state for one user request and its assistant response."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from myassistant.domain.conversations.message import ChatMessage, MessageRole


class TurnStatus(StrEnum):
    """Terminal and active states for a conversation turn."""

    STREAMING = "streaming"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TurnStateError(ValueError):
    """Raised when a turn is moved through an invalid state transition."""


@dataclass(slots=True)
class Turn:
    """Track one user message while the assistant is generating a reply."""

    user_message: ChatMessage
    id: UUID = field(default_factory=uuid4)
    status: TurnStatus = TurnStatus.STREAMING
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None
    error_code: str | None = None

    def __post_init__(self) -> None:
        """A turn always begins with a user message."""
        if self.user_message.role is not MessageRole.USER:
            raise ValueError("A turn must start with a user message.")

    def complete(self) -> None:
        """Mark the turn as completed after a valid assistant response."""
        self._finish(TurnStatus.COMPLETED)

    def fail(self, error_code: str) -> None:
        """Mark the turn as failed without retaining provider exception details."""
        normalized_code = error_code.strip()
        if not normalized_code:
            raise ValueError("A failure code is required.")
        self._finish(TurnStatus.FAILED, error_code=normalized_code)

    def cancel(self) -> None:
        """Mark the turn as cancelled by the caller or user."""
        self._finish(TurnStatus.CANCELLED)

    def _finish(
        self,
        status: TurnStatus,
        *,
        error_code: str | None = None,
    ) -> None:
        if self.status is not TurnStatus.STREAMING:
            raise TurnStateError(f"Cannot finish a turn that is already {self.status.value}.")
        self.status = status
        self.finished_at = datetime.now(UTC)
        self.error_code = error_code
