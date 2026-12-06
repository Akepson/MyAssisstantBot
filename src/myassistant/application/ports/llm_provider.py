"""Provider-neutral interface for language model integrations."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Protocol

from myassistant.domain.conversations.message import ChatMessage


@dataclass(frozen=True, slots=True)
class ProviderChunk:
    """One piece of text emitted by a model provider."""

    content: str


class LLMProvider(Protocol):
    """The application-facing contract implemented by model providers."""

    def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        """Stream a model response without exposing provider-specific types."""
        ...
