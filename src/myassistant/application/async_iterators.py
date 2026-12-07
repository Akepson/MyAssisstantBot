"""Utilities for deterministic cleanup of asynchronous streams."""

from collections.abc import Awaitable, Callable
from typing import cast


async def close_async_iterator(iterator: object) -> None:
    """Close an async iterator when it exposes an asynchronous close method."""
    close = getattr(iterator, "aclose", None)
    if close is None:
        return

    closer = cast(Callable[[], Awaitable[None]], close)
    await closer()
