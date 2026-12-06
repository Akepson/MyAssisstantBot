"""Tests for the provider-independent assistant reply use case."""

import asyncio

import pytest
from collections.abc import AsyncIterator, Sequence

from myassistant.application.conversations.events import (
    StreamCompleted,
    StreamDelta,
    StreamFailed,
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

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        self.received_model = model
        self.received_messages = tuple(messages)
        for content in self.chunks:
            yield ProviderChunk(content=content)
        if self.error is not None:
            raise self.error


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
    )


def test_request_timeout_must_be_positive() -> None:
    with pytest.raises(ValueError, match="request_timeout_seconds"):
        StreamAssistantReply(FakeLLMProvider(), request_timeout_seconds=0)
