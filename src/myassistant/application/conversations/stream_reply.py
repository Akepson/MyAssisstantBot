"""Application use case for streaming a reply from the configured model provider."""

import asyncio
import logging
from collections.abc import AsyncGenerator, Sequence

from myassistant.application.async_iterators import close_async_iterator
from myassistant.application.conversations.context import select_context
from myassistant.application.conversations.events import (
    AssistantStreamEvent,
    StreamCompleted,
    StreamDelta,
    StreamFailed,
    StreamStarted,
)
from myassistant.application.ports.errors import LLMProviderError
from myassistant.application.ports.llm_provider import LLMProvider
from myassistant.domain.conversations.message import ChatMessage

logger = logging.getLogger(__name__)


class StreamAssistantReply:
    """Coordinate a single assistant turn without owning conversation storage."""

    def __init__(
        self,
        provider: LLMProvider,
        *,
        max_context_messages: int = 40,
        request_timeout_seconds: float = 180.0,
    ) -> None:
        if max_context_messages < 2:
            raise ValueError("max_context_messages must be at least 2.")
        if request_timeout_seconds <= 0:
            raise ValueError("request_timeout_seconds must be greater than 0.")
        self._provider = provider
        self._max_context_messages = max_context_messages
        self._request_timeout_seconds = request_timeout_seconds

    async def execute(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncGenerator[AssistantStreamEvent, None]:
        """Stream a reply and convert provider output into stable application events.

        The caller owns the session history. It should append the returned assistant
        message only after receiving StreamCompleted.
        """
        selected_model = model.strip()
        if not selected_model:
            raise ValueError("A model name is required.")

        context = select_context(
            messages,
            max_messages=self._max_context_messages,
        )

        yield StreamStarted(model=selected_model)
        response_parts: list[str] = []

        provider_stream = self._provider.stream_chat(
            model=selected_model,
            messages=context,
        )
        try:
            async with asyncio.timeout(self._request_timeout_seconds):
                async for chunk in provider_stream:
                    if not chunk.content:
                        continue
                    response_parts.append(chunk.content)
                    yield StreamDelta(content=chunk.content)
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            logger.warning(
                "Model request timed out (model=%s, timeout_seconds=%s)",
                selected_model,
                self._request_timeout_seconds,
            )
            yield StreamFailed(
                code="request_timeout",
                message=(
                    "The model took too long to respond. Try again or choose a smaller model."
                ),
            )
            return
        except LLMProviderError as exc:
            logger.warning(
                "Model provider request failed (model=%s, code=%s)",
                selected_model,
                exc.code,
            )
            yield StreamFailed(code=exc.code, message=exc.public_message)
            return
        except Exception as exc:
            logger.error(
                "Unexpected assistant engine failure (model=%s, error_type=%s)",
                selected_model,
                type(exc).__name__,
            )
            yield StreamFailed(
                code="internal_error",
                message="Something went wrong while generating a response. Please try again.",
            )
            return
        finally:
            # Closing the provider iterator releases its underlying HTTP stream.
            await close_async_iterator(provider_stream)

        response = "".join(response_parts)
        if not response.strip():
            yield StreamFailed(
                code="empty_response",
                message="The selected model returned an empty response.",
            )
            return

        yield StreamCompleted(content=response)
