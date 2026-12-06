"""Asynchronous Ollama adapter for the provider-neutral application port."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from typing import Any

from ollama import AsyncClient, ResponseError

from myassistant.application.ports.errors import LLMProviderError
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.domain.conversations.message import ChatMessage


class OllamaProvider:
    """Translate the Ollama Python client into the application's LLM contract."""

    def __init__(self, host: str, client: AsyncClient | None = None) -> None:
        self._client = client or AsyncClient(host=host)

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        """Stream text fragments from Ollama without leaking SDK objects."""
        payload: list[dict[str, Any]] = [
            {"role": message.role.value, "content": message.content}
            for message in messages
        ]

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
