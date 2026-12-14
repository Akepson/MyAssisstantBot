"""Application use case for streaming a reply from the configured model provider."""

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Sequence

from myassistant.application.async_iterators import close_async_iterator
from myassistant.application.conversations.context import (
    ContextBudgetExceeded,
    select_context,
)
from myassistant.application.conversations.events import (
    AssistantStreamEvent,
    StreamCompleted,
    StreamDelta,
    StreamFailed,
    StreamRetrying,
    StreamStarted,
)
from myassistant.application.ports.errors import LLMProviderError
from myassistant.application.ports.llm_provider import LLMProvider, ProviderChunk
from myassistant.application.ports.model_context import ModelContextProvider
from myassistant.domain.conversations.message import ChatMessage

logger = logging.getLogger(__name__)

DEFAULT_FALLBACK_CONTEXT_TOKENS = 4_096
MODEL_CONTEXT_LOOKUP_TIMEOUT_SECONDS = 5.0


class StreamAssistantReply:
    """Coordinate a single assistant turn without owning conversation storage."""

    def __init__(
        self,
        provider: LLMProvider,
        *,
        model_context_provider: ModelContextProvider | None = None,
        max_context_messages: int = 40,
        max_context_tokens: int = 8_192,
        reserved_output_tokens: int = 1_024,
        request_timeout_seconds: float = 180.0,
        max_retries: int = 2,
        retry_base_delay_seconds: float = 0.25,
    ) -> None:
        if max_context_messages < 2:
            raise ValueError("max_context_messages must be at least 2.")
        if max_context_tokens < 512:
            raise ValueError("max_context_tokens must be at least 512.")
        if reserved_output_tokens < 1:
            raise ValueError("reserved_output_tokens must be greater than 0.")
        if request_timeout_seconds <= 0:
            raise ValueError("request_timeout_seconds must be greater than 0.")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative.")
        if retry_base_delay_seconds <= 0:
            raise ValueError("retry_base_delay_seconds must be greater than 0.")
        self._provider = provider
        self._model_context_provider = model_context_provider
        self._max_context_messages = max_context_messages
        self._max_context_tokens = max_context_tokens
        self._reserved_output_tokens = reserved_output_tokens
        self._request_timeout_seconds = request_timeout_seconds
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds

    async def _resolve_context_window(self, model: str) -> int | None:
        """Resolve a bounded context window; use a conservative fallback on lookup failure."""
        if self._model_context_provider is None:
            return None

        try:
            async with asyncio.timeout(
                min(self._request_timeout_seconds, MODEL_CONTEXT_LOOKUP_TIMEOUT_SECONDS)
            ):
                discovered = await self._model_context_provider.get_context_window_tokens(model)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning(
                "Model context lookup failed; using fallback (model=%s, error_type=%s)",
                model,
                type(exc).__name__,
            )
            discovered = None

        if discovered is None or isinstance(discovered, bool) or discovered < 1:
            discovered = DEFAULT_FALLBACK_CONTEXT_TOKENS

        return min(discovered, self._max_context_tokens)

    async def execute(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncGenerator[AssistantStreamEvent, None]:
        """Stream a reply; retry transient failures only before the first output delta.

        The caller owns the session history. It should append the returned assistant
        message only after receiving StreamCompleted. Once a delta is sent to the
        caller, the request is never restarted because doing so could duplicate text.
        """
        selected_model = model.strip()
        if not selected_model:
            raise ValueError("A model name is required.")

        yield StreamStarted(model=selected_model)

        context_window_tokens = await self._resolve_context_window(selected_model)
        max_output_tokens: int | None = None
        try:
            if context_window_tokens is None:
                context = select_context(
                    messages,
                    max_messages=self._max_context_messages,
                )
            else:
                max_output_tokens = min(
                    self._reserved_output_tokens,
                    max(1, context_window_tokens // 4),
                )
                context = select_context(
                    messages,
                    max_messages=self._max_context_messages,
                    max_tokens=context_window_tokens - max_output_tokens,
                )
        except ContextBudgetExceeded:
            yield StreamFailed(
                code="context_budget_exceeded",
                message=(
                    "This message is too long for the selected model's context window. "
                    "Shorten it or choose a model with a larger context window."
                ),
            )
            return

        response_parts: list[str] = []
        try:
            async with asyncio.timeout(self._request_timeout_seconds):
                for attempt_index in range(self._max_retries + 1):
                    provider_stream: AsyncIterator[ProviderChunk] | None = None
                    try:
                        provider_stream = (
                            self._provider.stream_chat(
                                model=selected_model,
                                messages=context,
                            )
                            if context_window_tokens is None
                            else self._provider.stream_chat(
                                model=selected_model,
                                messages=context,
                                context_window_tokens=context_window_tokens,
                                max_output_tokens=max_output_tokens,
                            )
                        )
                        async for chunk in provider_stream:
                            if not chunk.content:
                                continue
                            response_parts.append(chunk.content)
                            yield StreamDelta(content=chunk.content)
                    except LLMProviderError as exc:
                        should_retry = (
                            exc.retryable
                            and not response_parts
                            and attempt_index < self._max_retries
                        )
                        if not should_retry:
                            raise

                        delay_seconds = self._retry_base_delay_seconds * (2**attempt_index)
                        next_attempt = attempt_index + 2
                        logger.warning(
                            "Retrying model request before first output "
                            "(model=%s, attempt=%s, max_attempts=%s, code=%s)",
                            selected_model,
                            next_attempt,
                            self._max_retries + 1,
                            exc.code,
                        )
                        yield StreamRetrying(
                            attempt=next_attempt,
                            max_attempts=self._max_retries + 1,
                            delay_seconds=delay_seconds,
                        )
                        await asyncio.sleep(delay_seconds)
                        continue
                    finally:
                        if provider_stream is not None:
                            await close_async_iterator(provider_stream)
                    # A clean but empty provider stream is not considered transient.
                    break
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
                retryable=True,
            )
            return
        except LLMProviderError as exc:
            logger.warning(
                "Model provider request failed (model=%s, code=%s, retryable=%s)",
                selected_model,
                exc.code,
                exc.retryable,
            )
            yield StreamFailed(
                code=exc.code,
                message=exc.public_message,
                retryable=exc.retryable,
            )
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

        response = "".join(response_parts)
        if not response.strip():
            yield StreamFailed(
                code="empty_response",
                message="The selected model returned an empty response.",
            )
            return

        yield StreamCompleted(content=response)
