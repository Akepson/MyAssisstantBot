"""Application-owned storage contract for user-approved long-term memory."""

from typing import Protocol
from uuid import UUID

from myassistant.domain.memory.entities import MemoryItem


class MemoryRepository(Protocol):
    """Storage port deliberately separate from conversation history."""

    def list(self) -> tuple[MemoryItem, ...]:
        """Return approved memories, most recently updated first."""

    def get(self, memory_id: UUID) -> MemoryItem | None:
        """Return one memory or None when it does not exist."""

    def save(self, memory: MemoryItem) -> None:
        """Insert or replace a user-approved memory item."""

    def delete(self, memory_id: UUID) -> bool:
        """Delete one item and report whether it existed."""

    def delete_all(self) -> int:
        """Delete all memory rows and return the number removed."""
