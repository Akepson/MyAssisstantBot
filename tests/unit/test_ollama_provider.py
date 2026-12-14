"""Tests for the Ollama adapter using a small fake client."""

import asyncio
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from ollama import AsyncClient, ResponseError

from myassistant.application.ports.errors import LLMProviderError
from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.infrastructure.llm.ollama.provider import OllamaProvider


@dataclass(frozen=True)
class FakeModelDetails:
    parameter_size: str | None = None
    quantization_level: str | None = None


@dataclass(frozen=True)
class FakeInstalledModel:
    model: str | None
    size: int | None = None
    details: FakeModelDetails | None = None


@dataclass(frozen=True)
class FakeListResponse:
    models: tuple[FakeInstalledModel, ...]


@dataclass(frozen=True)
class FakeShowResponse:
    parameters: str | None = None
    modelinfo: Mapping[str, Any] | None = None


class FakeOllamaClient:
    """Mimic the small part of AsyncClient used by the adapter."""

    def __init__(
        self,
        content: tuple[str, ...] = (),
        error: Exception | None = None,
        models: tuple[FakeInstalledModel, ...] = (),
        show_response: FakeShowResponse | None = None,
    ) -> None:
        self.content = content
        self.error = error
        self.models = models
        self.show_response = show_response or FakeShowResponse()
        self.request_model: str | None = None
        self.request_messages: list[Mapping[str, Any]] = []
        self.request_options: Mapping[str, Any] | None = None

    async def list(self) -> FakeListResponse:
        if self.error is not None:
            raise self.error
        return FakeListResponse(models=self.models)

    async def show(self, model: str) -> FakeShowResponse:
        if self.error is not None:
            raise self.error
        return self.show_response

    async def chat(
        self,
        *,
        model: str,
        messages: Sequence[Mapping[str, Any]],
        stream: bool,
        options: Mapping[str, Any] | None = None,
    ) -> AsyncIterator[Any]:
        self.request_model = model
        self.request_messages = messages
        self.request_options = options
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


def test_ollama_adapter_lists_models_in_a_stable_order() -> None:
    fake_client = FakeOllamaClient(
        models=(
            FakeInstalledModel(
                model="zeta:latest",
                size=2_000_000,
                details=FakeModelDetails(
                    parameter_size="3B",
                    quantization_level="Q4_K_M",
                ),
            ),
            FakeInstalledModel(model="alpha:latest", size=1_000_000),
            FakeInstalledModel(model=None),
        )
    )
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    models = asyncio.run(provider.list_models())

    assert [model.name for model in models] == ["alpha:latest", "zeta:latest"]
    assert models[0].size_bytes == 1_000_000
    assert models[1].size_bytes == 2_000_000
    assert models[1].parameter_size == "3B"
    assert models[1].quantization_level == "Q4_K_M"


def test_ollama_adapter_returns_an_empty_tuple_when_no_models_are_installed() -> None:
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, FakeOllamaClient()),
    )

    assert asyncio.run(provider.list_models()) == ()


def test_model_list_connection_error_is_safe() -> None:
    fake_client = FakeOllamaClient(error=RuntimeError("private connection detail"))
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    try:
        asyncio.run(provider.list_models())
    except LLMProviderError as exc:
        assert exc.code == "provider_unavailable"
        assert exc.retryable is True
        assert "private connection detail" not in exc.public_message
    else:
        raise AssertionError("A connection problem should be reported.")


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
        assert exc.retryable is True
        assert "private connection detail" not in exc.public_message
    else:
        raise AssertionError("A connection problem should be reported.")


class ClosableFakeOllamaClient(FakeOllamaClient):
    """Fake SDK client whose streamed response records explicit closure."""

    def __init__(self) -> None:
        super().__init__()
        self.stream_closed = False

    async def chat(
        self,
        *,
        model: str,
        messages: Sequence[Mapping[str, Any]],
        stream: bool,
        options: Mapping[str, Any] | None = None,
    ) -> AsyncIterator[Any]:
        self.request_model = model
        self.request_messages = messages
        self.request_options = options

        async def chunks() -> AsyncIterator[Any]:
            try:
                yield type(
                    "FakeResponse",
                    (),
                    {"message": type("FakeMessage", (), {"content": "partial"})()},
                )()
                await asyncio.Event().wait()
            finally:
                self.stream_closed = True

        return chunks()


def test_closing_ollama_provider_stream_closes_sdk_stream() -> None:
    fake_client = ClosableFakeOllamaClient()
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    async def run() -> None:
        provider_stream = provider.stream_chat(
            model="llama3.2",
            messages=[ChatMessage(role=MessageRole.USER, content="Hello")],
        )
        first_chunk = await anext(provider_stream)
        assert first_chunk.content == "partial"
        await provider_stream.aclose()

    asyncio.run(run())

    assert fake_client.stream_closed


def test_context_window_prefers_configured_num_ctx_parameter() -> None:
    fake_client = FakeOllamaClient(
        show_response=FakeShowResponse(
            parameters="num_ctx 4096\ntemperature 0.8",
            modelinfo={"llama.context_length": 131_072},
        )
    )
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    assert asyncio.run(provider.get_context_window_tokens("llama3.2")) == 4096


def test_context_window_uses_model_architecture_metadata_when_not_configured() -> None:
    fake_client = FakeOllamaClient(
        show_response=FakeShowResponse(modelinfo={"llama.context_length": 131_072})
    )
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    assert asyncio.run(provider.get_context_window_tokens("llama3.2")) == 131_072


def test_context_window_metadata_failure_returns_none() -> None:
    fake_client = FakeOllamaClient(error=RuntimeError("private connection detail"))
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    assert asyncio.run(provider.get_context_window_tokens("llama3.2")) is None


def test_stream_chat_passes_context_and_output_limits_to_ollama() -> None:
    fake_client = FakeOllamaClient(content=("Answer",))
    provider = OllamaProvider(
        host="http://127.0.0.1:11434",
        client=cast(AsyncClient, fake_client),
    )

    async def run() -> list[str]:
        return [
            chunk.content
            async for chunk in provider.stream_chat(
                model="llama3.2",
                messages=[ChatMessage(role=MessageRole.USER, content="Hello")],
                context_window_tokens=8192,
                max_output_tokens=1024,
            )
        ]

    assert asyncio.run(run()) == ["Answer"]
    assert fake_client.request_options == {"num_ctx": 8192, "num_predict": 1024}


def test_ollama_response_errors_are_retryable_only_for_transient_statuses() -> None:
    async def get_error(status_code: int) -> LLMProviderError:
        fake_client = FakeOllamaClient(
            error=ResponseError("provider response", status_code=status_code)
        )
        provider = OllamaProvider(
            host="http://127.0.0.1:11434",
            client=cast(AsyncClient, fake_client),
        )
        try:
            async for _ in provider.stream_chat(
                model="llama3.2",
                messages=[ChatMessage(role=MessageRole.USER, content="Hello")],
            ):
                pass
        except LLMProviderError as exc:
            return exc
        raise AssertionError("The provider should have returned an error.")

    transient = asyncio.run(get_error(503))
    rate_limited = asyncio.run(get_error(429))
    invalid_request = asyncio.run(get_error(400))

    assert transient.retryable is True
    assert rate_limited.retryable is True
    assert invalid_request.retryable is False
