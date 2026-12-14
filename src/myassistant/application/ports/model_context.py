"""Application-owned contract for model context-window discovery."""

from typing import Protocol


class ModelContextProvider(Protocol):
    """Discover the context capacity for a named installed model."""

    async def get_context_window_tokens(self, model: str) -> int | None:
        """Return the model context window in tokens, or None when unknown."""
        ...
