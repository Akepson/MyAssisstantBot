"""Conversation messages shared by all model providers."""

from dataclasses import dataclass
from enum import StrEnum


class MessageRole(StrEnum):
    """Roles understood by the assistant conversation engine."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """A single message in the current conversation context."""

    role: MessageRole
    content: str

    def __post_init__(self) -> None:
        """Reject empty messages before they reach a provider."""
        if not self.content.strip():
            raise ValueError("Message content cannot be empty.")
