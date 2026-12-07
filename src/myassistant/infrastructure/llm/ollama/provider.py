"""Asynchronous Ollama adapter for the provider-neutral application port."""

import asyncio
from collections.abc import AsyncIterator, Sequence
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
    ) -> AsyncIterator[ProviderChunk]:
        """Stream text fragments from Ollama without leaking SDK objects."""
        payload: list[dict[str, Any]] = [
            {"role": message.role.value, "content": message.content} for message in messages
        ]

        stream: AsyncIterator[Any] | None = None
        try:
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
            ) from exc
        except Exception as exc:
            raise LLMProviderError(
                code="provider_unavailable",
                public_message=(
                    "Could not connect to Ollama. Make sure it is running and try again."
                ),
            ) from exc
        finally:
            if stream is not None:
                await close_async_iterator(stream)
