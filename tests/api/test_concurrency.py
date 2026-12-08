"""API tests proving that simultaneous model generations stay bounded."""

import asyncio
from collections.abc import AsyncIterator, Sequence

from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.config.settings import Settings
from myassistant.domain.conversations.message import ChatMessage
from myassistant.domain.models.available_model import AvailableModel


class FakeModelCatalog:
    async def list_models(self) -> tuple[AvailableModel, ...]:
        return (AvailableModel(name="llama3.2:latest"),)


class BlockingLLMProvider:
    def __init__(self) -> None:
        self.active_generations = 0
        self.maximum_active_generations = 0
        self.two_generations_started = asyncio.Event()
        self.release_generations = asyncio.Event()

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        self.active_generations += 1
        self.maximum_active_generations = max(
            self.maximum_active_generations,
            self.active_generations,
        )
        if self.active_generations == 2:
            self.two_generations_started.set()

        try:
            await self.release_generations.wait()
            yield ProviderChunk(content="Done")
        finally:
            self.active_generations -= 1


def test_model_generations_do_not_exceed_the_configured_limit() -> None:
    async def run() -> int:
        provider = BlockingLLMProvider()
        application = create_app(
            model_catalog_provider=FakeModelCatalog(),
            llm_provider=provider,
            settings=Settings(_env_file=None, max_concurrent_generations=2, environment="test"),
        )
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            created = await asyncio.gather(
                client.post("/api/v1/conversations", json={}),
                client.post("/api/v1/conversations", json={}),
                client.post("/api/v1/conversations", json={}),
            )
            conversation_ids = [response.json()["id"] for response in created]

            requests = [
                asyncio.create_task(
                    client.post(
                        f"/api/v1/conversations/{conversation_id}/messages",
                        json={"content": "Please respond."},
                    )
                )
                for conversation_id in conversation_ids
            ]

            await asyncio.wait_for(provider.two_generations_started.wait(), timeout=2)
            assert provider.active_generations == 2
            assert provider.maximum_active_generations == 2

            provider.release_generations.set()
            responses = await asyncio.gather(*requests)

        assert all(response.status_code == 200 for response in responses)
        return provider.maximum_active_generations

    assert asyncio.run(run()) == 2
