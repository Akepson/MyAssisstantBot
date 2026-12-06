"""Tests for the Ollama adapter using a small fake client."""

import asyncio
from collections.abc import AsyncIterator, Mapping
from typing import Any, cast

from ollama import AsyncClient, ResponseError

from myassistant.application.ports.errors import LLMProviderError
from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.infrastructure.llm.ollama.provider import OllamaProvider


class FakeOllamaClient:
    """Mimic the small part of AsyncClient used by the adapter."""

    def __init__(
        self,
        content: tuple[str, ...] = (),
        error: Exception | None = None,
    ) -> None:
        self.content = content
        self.error = error
        self.request_model: str | None = None
        self.request_messages: list[Mapping[str, Any]] = []

    async def chat(
        self,
        *,
        model: str,
        messages: list[Mapping[str, Any]],
        stream: bool,
    ) -> AsyncIterator[Any]:
        self.request_model = model
        self.request_messages = messages
        if self.error is not None:
            raise self.error

        async def chunks() -> AsyncIterator[Any]:
            for content in self.content:
                yield type(
                    "FakeResponse",
                    (),
                    {"message": type("FakeMessage", (), {"content": content})()},
                )()

        return chunks()


def test_ollama_adapter_maps_stream_chunks_and_messages() -> None:
    fake_client = FakeOllamaClient(content=("Good", " morning"))
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )
    messages = [
        ChatMessage(role=MessageRole.SYSTEM, content="Be helpful."),
        ChatMessage(role=MessageRole.USER, content="Say hello."),
    ]

    async def run() -> list[str]:
        return [
            chunk.content
            async for chunk in provider.stream_chat(model="llama3.2", messages=messages)
        ]

    assert asyncio.run(run()) == ["Good", " morning"]
    assert fake_client.request_model == "llama3.2"
    assert fake_client.request_messages == [
        {"role": "system", "content": "Be helpful."},
        {"role": "user", "content": "Say hello."},
    ]


def test_missing_model_has_a_helpful_error_message() -> None:
    fake_client = FakeOllamaClient(error=ResponseError("model not found", status_code=404))
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    async def run() -> None:
        async for _ in provider.stream_chat(
            model="missing-model",
            messages=[ChatMessage(role=MessageRole.USER, content="Hello")],
        ):
            pass

    try:
        asyncio.run(run())
    except LLMProviderError as exc:
        assert exc.code == "model_not_found"
        assert "ollama pull missing-model" in exc.public_message
    else:
        raise AssertionError("The missing model should be reported.")


def test_connection_error_does_not_expose_exception_details() -> None:
    fake_client = FakeOllamaClient(error=RuntimeError("private connection detail"))
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    async def run() -> None:
        async for _ in provider.stream_chat(
            model="llama3.2",
            messages=[ChatMessage(role=MessageRole.USER, content="Hello")],
        ):
            pass

    try:
        asyncio.run(run())
    except LLMProviderError as exc:
        assert exc.code == "provider_unavailable"
        assert "private connection detail" not in exc.public_message
    else:
        raise AssertionError("A connection problem should be reported.")
