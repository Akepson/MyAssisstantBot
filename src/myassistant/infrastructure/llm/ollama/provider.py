"""Asynchronous Ollama adapter for the provider-neutral application port."""

import asyncio
import re
from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any

from ollama import AsyncClient, ResponseError

from myassistant.application.async_iterators import close_async_iterator
from myassistant.application.ports.errors import LLMProviderError
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.domain.conversations.message import ChatMessage
from myassistant.domain.models.available_model import AvailableModel


class OllamaProvider:
    """Translate the Ollama Python client into application-owned contracts."""

    def __init__(self, host: str, client: AsyncClient | None = None) -> None:
        self._client = client or AsyncClient(host=host)
        self._context_window_cache: dict[str, int] = {}

    async def get_context_window_tokens(self, model: str) -> int | None:
        """Read a model's configured or architecture context length from Ollama."""
        cached = self._context_window_cache.get(model)
        if cached is not None:
            return cached

        try:
            response = await self._client.show(model)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Metadata is advisory; the application has a conservative fallback.
            return None

        parameters = getattr(response, "parameters", None)
        if isinstance(parameters, str):
            match = re.search(r"(?im)^\s*num_ctx\s+(\d+)\s*$", parameters)
            if match is not None:
                context_length = int(match.group(1))
                if context_length > 0:
                    self._context_window_cache[model] = context_length
                    return context_length

        model_info = getattr(response, "modelinfo", None)
        if model_info is None:
            model_info = getattr(response, "model_info", None)
        if isinstance(model_info, Mapping):
            for key, value in model_info.items():
                if (
                    isinstance(key, str)
                    and (key == "context_length" or key.endswith(".context_length"))
                    and isinstance(value, int)
                    and not isinstance(value, bool)
                    and value > 0
                ):
                    self._context_window_cache[model] = value
                    return value
        return None

    async def list_models(self) -> tuple[AvailableModel, ...]:
        """Discover models installed in the configured Ollama instance."""
        try:
            response = await self._client.list()
        except asyncio.CancelledError:
            raise
        except ResponseError as exc:
            raise LLMProviderError(
                code="provider_error",
                public_message="Ollama returned an error while listing installed models.",
            ) from exc
        except Exception as exc:
            raise LLMProviderError(
                code="provider_unavailable",
                public_message=(
                    "Could not connect to Ollama. Make sure it is running and try again."
                ),
                retryable=True,
            ) from exc

        available: list[AvailableModel] = []
        for model in response.models:
            name = model.model
            if not name:
                continue

            details = model.details
            available.append(
                AvailableModel(
                    name=name,
                    size_bytes=int(model.size) if model.size is not None else None,
                    parameter_size=details.parameter_size if details is not None else None,
                    quantization_level=(
                        details.quantization_level if details is not None else None
                    ),
                )
            )

        return tuple(sorted(available, key=lambda item: item.name.casefold()))

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
        context_window_tokens: int | None = None,
        max_output_tokens: int | None = None,
    ) -> AsyncIterator[ProviderChunk]:
        """Stream text fragments from Ollama without leaking SDK objects."""
        payload: list[dict[str, Any]] = [
            {"role": message.role.value, "content": message.content} for message in messages
        ]

        stream: AsyncIterator[Any] | None = None
        try:
            options: dict[str, int] = {}
            if context_window_tokens is not None:
                options["num_ctx"] = context_window_tokens
            if max_output_tokens is not None:
                options["num_predict"] = max_output_tokens
            if options:
                stream = await self._client.chat(
                    model=model,
                    messages=payload,
                    stream=True,
                    options=options,
                )
            else:
                stream = await self._client.chat(
                    model=model,
                    messages=payload,
                    stream=True,
                )
            async for response in stream:
                content = response.message.content or ""
                if content:
                    yield ProviderChunk(content=content)
        except asyncio.CancelledError:
            raise
        except ResponseError as exc:
            if exc.status_code == 404:
                raise LLMProviderError(
                    code="model_not_found",
                    public_message=(
                        f"The model '{model}' is not available in Ollama. "
                        f"Run 'ollama pull {model}' and try again."
                    ),
                ) from exc
            raise LLMProviderError(
                code="provider_error",
                public_message="Ollama returned an error while generating a response.",
                retryable=exc.status_code in {408, 425, 429} or exc.status_code >= 500,
            ) from exc
        except Exception as exc:
            raise LLMProviderError(
                code="provider_unavailable",
                public_message=(
                    "Could not connect to Ollama. Make sure it is running and try again."
                ),
                retryable=True,
            ) from exc
        finally:
            if stream is not None:
                await close_async_iterator(stream)
