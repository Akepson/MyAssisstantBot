"""Application-owned storage contract for completed conversation sessions."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from myassistant.domain.conversations.message import ChatMessage


@dataclass(frozen=True, slots=True)
class StoredConversation:
    """A durable snapshot containing only committed conversation messages."""

    id: UUID
    title: str
    model: str
    created_at: datetime
    updated_at: datetime
    messages: tuple[ChatMessage, ...]


class ConversationRepository(Protocol):
    """Storage adapter contract used by the conversation application service."""

    def list(self) -> tuple[StoredConversation, ...]:
        """Return saved conversations, most recently active first."""

    def save(self, conversation: StoredConversation) -> None:
        """Insert or replace a committed conversation snapshot."""

    def delete(self, conversation_id: UUID) -> None:
        """Permanently delete one saved conversation and its messages."""

    def delete_all(self) -> None:
        """Permanently delete every saved conversation and message."""
