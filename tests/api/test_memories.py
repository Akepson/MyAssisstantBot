"""Contract tests for explicitly approved, separate long-term memory storage."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.config.settings import Settings
from myassistant.domain.conversations.message import ChatMessage
from myassistant.domain.models.available_model import AvailableModel


class FakeModelCatalog:
    async def list_models(self) -> tuple[AvailableModel, ...]:
        return (AvailableModel(name="llama3.2:latest"),)


class FakeLLMProvider:
    def __init__(self) -> None:
        self.messages: list[tuple[ChatMessage, ...]] = []

    async def stream_chat(
        self, *, model: str, messages: Sequence[ChatMessage]
    ) -> AsyncIterator[ProviderChunk]:
        self.messages.append(tuple(messages))
        yield ProviderChunk(content="OK")


def _create_app(tmp_path: Path, provider: FakeLLMProvider | None = None):
    return create_app(
        model_catalog_provider=FakeModelCatalog(),
        llm_provider=provider or FakeLLMProvider(),
        settings=Settings(
            _env_file=None,
            environment="test",
            persistence_settings_path=tmp_path / "settings.json",
            database_path=tmp_path / "history.sqlite3",
            memory_database_path=tmp_path / "memory.sqlite3",
        ),
    )


def test_reading_empty_memory_does_not_create_database(tmp_path: Path) -> None:
    application = _create_app(tmp_path)
    try:

        async def run() -> dict[str, object]:
            async with AsyncClient(
                transport=ASGITransport(app=application), base_url="http://127.0.0.1"
            ) as client:
                response = await client.get("/api/v1/memories")
                assert response.status_code == 200
                return response.json()

        assert asyncio.run(run()) == {"memories": [], "database_available": False}
        assert not (tmp_path / "memory.sqlite3").exists()
    finally:
        application.state.memory_store.close()
        application.state.persistence_manager.close()


def test_missing_consent_is_rejected_without_creating_database(tmp_path: Path) -> None:
    application = _create_app(tmp_path)
    try:

        async def run() -> int:
            async with AsyncClient(
                transport=ASGITransport(app=application), base_url="http://127.0.0.1"
            ) as client:
                response = await client.post(
                    "/api/v1/memories",
                    json={"content": "Prefers concise answers", "category": "preference"},
                )
                return response.status_code

        assert asyncio.run(run()) == 422
        assert not (tmp_path / "memory.sqlite3").exists()
    finally:
        application.state.memory_store.close()
        application.state.persistence_manager.close()


def test_memory_crud_export_and_full_purge(tmp_path: Path) -> None:
    application = _create_app(tmp_path)
    path = tmp_path / "memory.sqlite3"
    try:

        async def run() -> None:
            async with AsyncClient(
                transport=ASGITransport(app=application), base_url="http://127.0.0.1"
            ) as client:
                created = await client.post(
                    "/api/v1/memories",
                    json={
                        "content": "Prefers practical answers.",
                        "category": "preference",
                        "consent_confirmed": True,
                    },
                )
                assert created.status_code == 201
                item = created.json()
                assert item["provenance"] == "user_confirmed" and item["consented_at"]
                assert path.is_file()
                updated = await client.put(
                    "/api/v1/memories/" + item["id"],
                    json={
                        "content": "Prefers short, practical answers.",
                        "category": "preference",
                        "consent_confirmed": True,
                    },
                )
                assert updated.status_code == 200
                assert updated.json()["consented_at"] == item["consented_at"]
                exported = await client.get("/api/v1/memories/export")
                assert exported.status_code == 200
                assert exported.headers["cache-control"] == "no-store"
                assert exported.json()["format_version"] == 1
                assert len(exported.json()["memories"]) == 1
                purged = await client.delete("/api/v1/memories")
                assert purged.status_code == 200
                assert purged.json() == {
                    "memories_deleted": 1,
                    "database_file_removed": True,
                }
                assert not path.exists()
                after = await client.get("/api/v1/memories")
                assert after.json() == {"memories": [], "database_available": False}

        asyncio.run(run())
    finally:
        application.state.memory_store.close()
        application.state.persistence_manager.close()


def test_memory_is_reference_context_but_not_part_of_transcript(tmp_path: Path) -> None:
    provider = FakeLLMProvider()
    application = _create_app(tmp_path, provider)
    try:

        async def run() -> None:
            async with AsyncClient(
                transport=ASGITransport(app=application), base_url="http://127.0.0.1"
            ) as client:
                saved = await client.post(
                    "/api/v1/memories",
                    json={
                        "content": "The project is named Akepson.",
                        "category": "project",
                        "consent_confirmed": True,
                    },
                )
                assert saved.status_code == 201
                created = await client.post("/api/v1/conversations", json={})
                conversation_id = created.json()["id"]
                reply = await client.post(
                    f"/api/v1/conversations/{conversation_id}/messages",
                    json={"content": "What is my project called?"},
                )
                assert reply.status_code == 200 and "message.completed" in reply.text
                detail = await client.get(f"/api/v1/conversations/{conversation_id}")
                assert [item["content"] for item in detail.json()["messages"]] == [
                    "What is my project called?",
                    "OK",
                ]

        asyncio.run(run())
        system = provider.messages[0][0]
        assert "user-approved memory" in system.content.lower()
        assert "The project is named Akepson." in system.content
    finally:
        application.state.memory_store.close()
        application.state.persistence_manager.close()


def test_deleting_conversation_database_does_not_delete_memory(tmp_path: Path) -> None:
    application = _create_app(tmp_path)
    try:

        async def run() -> None:
            async with AsyncClient(
                transport=ASGITransport(app=application), base_url="http://127.0.0.1"
            ) as client:
                saved = await client.post(
                    "/api/v1/memories",
                    json={
                        "content": "Keep memory separate from chats.",
                        "category": "preference",
                        "consent_confirmed": True,
                    },
                )
                assert saved.status_code == 201
                activated = await client.put(
                    "/api/v1/settings/persistence",
                    json={"persistence_mode": "local"},
                )
                assert activated.status_code == 200
                deleted = await client.delete("/api/v1/settings/persistence/history")
                assert deleted.status_code == 200
                listed = await client.get("/api/v1/memories")
                assert [item["content"] for item in listed.json()["memories"]] == [
                    "Keep memory separate from chats."
                ]
                assert (tmp_path / "memory.sqlite3").is_file()
                assert not (tmp_path / "history.sqlite3").exists()

        asyncio.run(run())
    finally:
        application.state.memory_store.close()
        application.state.persistence_manager.close()
