"""Immutable domain entity for explicitly approved memory items."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID, uuid4


class MemoryCategory(StrEnum):
    """Small, user-selected classification for a saved memory."""

    PREFERENCE = "preference"
    PERSONAL_CONTEXT = "personal_context"
    PROJECT = "project"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class MemoryItem:
    """A fact or preference that the user explicitly approved for future use."""

    id: UUID
    content: str
    category: MemoryCategory
    created_at: datetime
    updated_at: datetime
    consented_at: datetime
    provenance: Literal["user_confirmed"] = "user_confirmed"

    def __post_init__(self) -> None:
        """Keep memory values bounded and non-empty at the domain boundary."""
        if not self.content.strip():
            raise ValueError("Memory content cannot be empty.")
        if len(self.content) > 2_000:
            raise ValueError("Memory content cannot exceed 2000 characters.")

    @classmethod
    def create(cls, content: str, category: MemoryCategory) -> "MemoryItem":
        """Create a new memory with an explicit, auditable consent timestamp."""
        now = datetime.now(UTC)
        return cls(
            id=uuid4(),
            content=content.strip(),
            category=category,
            created_at=now,
            updated_at=now,
            consented_at=now,
        )

    def revise(self, content: str, category: MemoryCategory) -> "MemoryItem":
        """Return an edited value while retaining the original consent record."""
        return MemoryItem(
            id=self.id,
            content=content.strip(),
            category=category,
            created_at=self.created_at,
            updated_at=datetime.now(UTC),
            consented_at=self.consented_at,
            provenance=self.provenance,
        )
