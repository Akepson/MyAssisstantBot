"""Tests for the provider-independent assistant reply use case."""

import asyncio
from collections.abc import AsyncIterator, Sequence

import pytest

from myassistant.application.conversations.events import (
    StreamCompleted,
    StreamDelta,
    StreamFailed,
    StreamRetrying,
    StreamStarted,
)
from myassistant.application.conversations.stream_reply import StreamAssistantReply
from myassistant.application.ports.errors import LLMProviderError
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.domain.conversations.message import ChatMessage, MessageRole


class FakeLLMProvider:
    """A predictable provider for tests that do not need a model runtime."""

    def __init__(
        self,
        chunks: Sequence[str] = (),
        error: Exception | None = None,
    ) -> None:
        self.chunks = chunks
        self.error = error
        self.received_model: str | None = None
        self.received_messages: tuple[ChatMessage, ...] = ()
        self.received_context_window: int | None = None
        self.received_max_output: int | None = None

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
        context_window_tokens: int | None = None,
        max_output_tokens: int | None = None,
    ) -> AsyncIterator[ProviderChunk]:
        self.received_model = model
        self.received_messages = tuple(messages)
        self.received_context_window = context_window_tokens
        self.received_max_output = max_output_tokens
        for content in self.chunks:
            yield ProviderChunk(content=content)
        if self.error is not None:
            raise self.error


class FakeModelContextProvider:
    def __init__(
        self,
        context_window: int | None = 4096,
        error: Exception | None = None,
    ) -> None:
        self.context_window = context_window
        self.error = error
        self.requested_model: str | None = None

    async def get_context_window_tokens(self, model: str) -> int | None:
        self.requested_model = model
        if self.error is not None:
            raise self.error
        return self.context_window


def user_message(content: str = "Hello") -> ChatMessage:
    return ChatMessage(role=MessageRole.USER, content=content)


def test_stream_reply_emits_started_deltas_and_completed_events() -> None:
    provider = FakeLLMProvider(chunks=("Hello", ", ", "there!"))
    use_case = StreamAssistantReply(provider)

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="  local-model  ",
                messages=[user_message()],
            )
        ]

    events = asyncio.run(run())

    assert isinstance(events[0], StreamStarted)
    assert events[0].model == "local-model"
    assert events[1:4] == [
        StreamDelta(content="Hello"),
        StreamDelta(content=", "),
        StreamDelta(content="there!"),
    ]
    assert events[-1] == StreamCompleted(content="Hello, there!")
    assert provider.received_model == "local-model"


def test_stream_reply_passes_a_bounded_context_to_the_provider() -> None:
    provider = FakeLLMProvider(chunks=("Answer",))
    use_case = StreamAssistantReply(provider, max_context_messages=3)
    messages = [
        ChatMessage(role=MessageRole.SYSTEM, content="Be concise."),
        ChatMessage(role=MessageRole.USER, content="First question"),
        ChatMessage(role=MessageRole.ASSISTANT, content="First answer"),
        ChatMessage(role=MessageRole.USER, content="Latest question"),
    ]

    async def run() -> list[object]:
        return [event async for event in use_case.execute(model="test", messages=messages)]

    asyncio.run(run())

    assert provider.received_messages == (messages[0], messages[2], messages[3])


def test_model_aware_budget_trims_context_and_reserves_output_tokens() -> None:
    provider = FakeLLMProvider(chunks=("Answer",))
    context_provider = FakeModelContextProvider(512)
    use_case = StreamAssistantReply(
        provider,
        model_context_provider=context_provider,
        max_context_tokens=1024,
        reserved_output_tokens=128,
    )
    messages = [
        ChatMessage(role=MessageRole.SYSTEM, content="Be helpful."),
        ChatMessage(role=MessageRole.USER, content="x" * 900),
        ChatMessage(role=MessageRole.ASSISTANT, content="y" * 900),
        ChatMessage(role=MessageRole.USER, content="z" * 30),
    ]

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="small-model",
                messages=messages,
            )
        ]

    asyncio.run(run())

    assert context_provider.requested_model == "small-model"
    assert provider.received_messages == (messages[0], messages[2], messages[3])
    assert provider.received_context_window == 512
    assert provider.received_max_output == 128


def test_model_aware_budget_caps_large_model_context() -> None:
    provider = FakeLLMProvider(chunks=("Answer",))
    use_case = StreamAssistantReply(
        provider,
        model_context_provider=FakeModelContextProvider(131_072),
        max_context_tokens=8192,
        reserved_output_tokens=1024,
    )

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="large-model",
                messages=[user_message()],
            )
        ]

    asyncio.run(run())

    assert provider.received_context_window == 8192
    assert provider.received_max_output == 1024


def test_model_aware_budget_returns_safe_failure_for_oversized_required_messages() -> None:
    provider = FakeLLMProvider(chunks=("This should not be requested",))
    use_case = StreamAssistantReply(
        provider,
        model_context_provider=FakeModelContextProvider(512),
        max_context_tokens=512,
        reserved_output_tokens=128,
    )
    messages = [
        ChatMessage(role=MessageRole.SYSTEM, content="s" * 600),
        ChatMessage(role=MessageRole.USER, content="u" * 600),
    ]

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="small-model",
                messages=messages,
            )
        ]

    events = asyncio.run(run())

    assert events[0] == StreamStarted(model="small-model")
    assert events[-1] == StreamFailed(
        code="context_budget_exceeded",
        message=(
            "This message is too long for the selected model's context window. "
            "Shorten it or choose a model with a larger context window."
        ),
    )
    assert provider.received_model is None


def test_context_metadata_failure_uses_safe_fallback_window() -> None:
    provider = FakeLLMProvider(chunks=("Answer",))
    context_provider = FakeModelContextProvider(
        error=RuntimeError("private metadata error"),
    )
    use_case = StreamAssistantReply(provider, model_context_provider=context_provider)

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="unknown-model",
                messages=[user_message()],
            )
        ]

    asyncio.run(run())

    assert provider.received_context_window == 4096
    assert provider.received_max_output == 1024



class ScriptedLLMProvider:
    """Return one scripted outcome per new provider connection attempt."""

    def __init__(
        self,
        outcomes: Sequence[tuple[Sequence[str], Exception | None]],
    ) -> None:
        self.outcomes = tuple(outcomes)
        self.calls = 0

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
        context_window_tokens: int | None = None,
        max_output_tokens: int | None = None,
    ) -> AsyncIterator[ProviderChunk]:
        outcome_index = min(self.calls, len(self.outcomes) - 1)
        self.calls += 1
        chunks, error = self.outcomes[outcome_index]
        for content in chunks:
            yield ProviderChunk(content=content)
        if error is not None:
            raise error


def transient_provider_error() -> LLMProviderError:
    return LLMProviderError(
        code="provider_unavailable",
        public_message="Ollama is temporarily unavailable.",
        retryable=True,
    )


def test_transient_failure_before_first_delta_is_retried() -> None:
    provider = ScriptedLLMProvider(
        (
            ((), transient_provider_error()),
            (("Recovered", " response"), None),
        )
    )
    use_case = StreamAssistantReply(
        provider,
        max_retries=1,
        retry_base_delay_seconds=0.001,
    )

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="test",
                messages=[user_message()],
            )
        ]

    events = asyncio.run(run())

    assert provider.calls == 2
    assert events[0] == StreamStarted(model="test")
    assert events[1] == StreamRetrying(
        attempt=2,
        max_attempts=2,
        delay_seconds=0.001,
    )
    assert events[-3:] == [
        StreamDelta(content="Recovered"),
        StreamDelta(content=" response"),
        StreamCompleted(content="Recovered response"),
    ]


def test_non_retryable_failure_is_not_retried() -> None:
    failure = LLMProviderError(
        code="model_not_found",
        public_message="The model is missing.",
    )
    provider = ScriptedLLMProvider((((), failure), (("should not run",), None)))
    use_case = StreamAssistantReply(
        provider,
        max_retries=3,
        retry_base_delay_seconds=0.001,
    )

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="test",
                messages=[user_message()],
            )
        ]

    events = asyncio.run(run())

    assert provider.calls == 1
    assert not any(isinstance(event, StreamRetrying) for event in events)
    assert events[-1] == StreamFailed(
        code="model_not_found",
        message="The model is missing.",
    )


def test_failure_after_first_delta_is_not_retried() -> None:
    provider = ScriptedLLMProvider(
        (
            (("partial",), transient_provider_error()),
            (("duplicate output",), None),
        )
    )
    use_case = StreamAssistantReply(
        provider,
        max_retries=3,
        retry_base_delay_seconds=0.001,
    )

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="test",
                messages=[user_message()],
            )
        ]

    events = asyncio.run(run())

    assert provider.calls == 1
    assert events[-2:] == [
        StreamDelta(content="partial"),
        StreamFailed(
            code="provider_unavailable",
            message="Ollama is temporarily unavailable.",
            retryable=True,
        ),
    ]
    assert not any(isinstance(event, StreamRetrying) for event in events)


def test_retry_limit_is_bounded_and_reports_final_provider_error() -> None:
    provider = ScriptedLLMProvider(
        (
            ((), transient_provider_error()),
            ((), transient_provider_error()),
            ((), transient_provider_error()),
        )
    )
    use_case = StreamAssistantReply(
        provider,
        max_retries=2,
        retry_base_delay_seconds=0.001,
    )

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="test",
                messages=[user_message()],
            )
        ]

    events = asyncio.run(run())

    retries = [event for event in events if isinstance(event, StreamRetrying)]
    assert provider.calls == 3
    assert [event.attempt for event in retries] == [2, 3]
    assert [event.delay_seconds for event in retries] == [0.001, 0.002]
    assert events[-1] == StreamFailed(
        code="provider_unavailable",
        message="Ollama is temporarily unavailable.",
        retryable=True,
    )


def test_cancellation_during_retry_backoff_stops_reconnecting() -> None:
    provider = ScriptedLLMProvider((((), transient_provider_error()), (("never",), None)))
    use_case = StreamAssistantReply(
        provider,
        max_retries=2,
        retry_base_delay_seconds=1,
    )

    async def run() -> None:
        async def consume() -> None:
            async for event in use_case.execute(
                model="test",
                messages=[user_message()],
            ):
                if isinstance(event, StreamRetrying):
                    task = asyncio.current_task()
                    assert task is not None
                    task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await consume()

    asyncio.run(run())
    assert provider.calls == 1


def test_retry_configuration_requires_safe_values() -> None:
    with pytest.raises(ValueError, match="max_retries"):
        StreamAssistantReply(FakeLLMProvider(), max_retries=-1)
    with pytest.raises(ValueError, match="retry_base_delay_seconds"):
        StreamAssistantReply(FakeLLMProvider(), retry_base_delay_seconds=0)


def test_provider_errors_are_returned_as_safe_events() -> None:
    provider = FakeLLMProvider(
        error=LLMProviderError(
            code="provider_unavailable",
            public_message="Ollama is not available.",
        )
    )
    use_case = StreamAssistantReply(provider)

    async def run() -> list[object]:
        return [event async for event in use_case.execute(model="test", messages=[user_message()])]

    events = asyncio.run(run())

    assert events[0] == StreamStarted(model="test")
    assert events[-1] == StreamFailed(
        code="provider_unavailable",
        message="Ollama is not available.",
    )


def test_unexpected_errors_do_not_leak_exception_details() -> None:
    provider = FakeLLMProvider(error=RuntimeError("private request payload"))
    use_case = StreamAssistantReply(provider)

    async def run() -> list[object]:
        return [event async for event in use_case.execute(model="test", messages=[user_message()])]

    events = asyncio.run(run())

    assert events[-1] == StreamFailed(
        code="internal_error",
        message="Something went wrong while generating a response. Please try again.",
    )


def test_empty_provider_response_is_reported() -> None:
    provider = FakeLLMProvider(chunks=("", "  "))
    use_case = StreamAssistantReply(provider)

    async def run() -> list[object]:
        return [event async for event in use_case.execute(model="test", messages=[user_message()])]

    events = asyncio.run(run())

    assert events[-1] == StreamFailed(
        code="empty_response",
        message="The selected model returned an empty response.",
    )


def test_cancellation_is_not_converted_into_a_provider_error() -> None:
    provider = FakeLLMProvider(error=asyncio.CancelledError())
    use_case = StreamAssistantReply(provider)

    async def run() -> None:
        async for _ in use_case.execute(model="test", messages=[user_message()]):
            pass

    try:
        asyncio.run(run())
    except asyncio.CancelledError:
        pass
    else:
        raise AssertionError("Cancellation should propagate to the caller.")


def test_request_timeout_is_reported_as_a_safe_event() -> None:
    class SlowProvider:
        async def stream_chat(
            self,
            *,
            model: str,
            messages: Sequence[ChatMessage],
        ) -> AsyncIterator[ProviderChunk]:
            await asyncio.sleep(0.05)
            yield ProviderChunk(content="This response arrives too late.")

    use_case = StreamAssistantReply(
        SlowProvider(),
        request_timeout_seconds=0.001,
    )

    async def run() -> list[object]:
        return [
            event
            async for event in use_case.execute(
                model="test",
                messages=[user_message()],
            )
        ]

    events = asyncio.run(run())

    assert events[0] == StreamStarted(model="test")
    assert events[-1] == StreamFailed(
        code="request_timeout",
        message="The model took too long to respond. Try again or choose a smaller model.",
        retryable=True,
    )


def test_request_timeout_must_be_positive() -> None:
    with pytest.raises(ValueError, match="request_timeout_seconds"):
        StreamAssistantReply(FakeLLMProvider(), request_timeout_seconds=0)


def test_token_budget_configuration_must_be_safe() -> None:
    with pytest.raises(ValueError, match="max_context_tokens"):
        StreamAssistantReply(FakeLLMProvider(), max_context_tokens=128)
