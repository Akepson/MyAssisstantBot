"""Contract tests for live, persistent privacy settings."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.config.settings import Settings
from myassistant.domain.conversations.message import ChatMessage
from myassistant.domain.models.available_model import AvailableModel
from myassistant.infrastructure.persistence.sqlite.database import SQLiteDatabase
from myassistant.infrastructure.persistence.sqlite.repository import SQLiteConversationRepository


class FakeModelCatalog:
    async def list_models(self) -> tuple[AvailableModel, ...]:
        return (AvailableModel(name="llama3.2:latest"),)


class FakeLLMProvider:
    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        yield ProviderChunk(content="OK")


def _create_app(tmp_path: Path, *, database_path: Path | None = None):
    return create_app(
        model_catalog_provider=FakeModelCatalog(),
        llm_provider=FakeLLMProvider(),
        settings=Settings(
            _env_file=None,
            environment="test",
            persistence_settings_path=tmp_path / "settings.json",
            database_path=database_path or tmp_path / "history.sqlite3",
        ),
    )


async def _settings(client: AsyncClient) -> dict[str, object]:
    response = await client.get("/api/v1/settings")
    assert response.status_code == 200
    return response.json()


def test_settings_default_to_ephemeral_and_report_source(tmp_path: Path) -> None:
    application = _create_app(tmp_path)
    try:

        async def run() -> dict[str, object]:
            transport = ASGITransport(app=application)
            async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
                return await _settings(client)

        payload = asyncio.run(run())
        assert payload == {
            "persistence_mode": "ephemeral",
            "configuration_source": "default",
            "change_requires_restart": False,
            "local_history_available": False,
        }
        assert application.state.conversation_database is None
        assert not (tmp_path / "history.sqlite3").exists()
    finally:
        application.state.persistence_manager.close()


def test_persistence_can_be_changed_live_and_survives_restart(tmp_path: Path) -> None:
    database_path = tmp_path / "history.sqlite3"
    application = _create_app(tmp_path, database_path=database_path)

    async def switch_modes() -> tuple[dict[str, object], dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            enabled = await client.put(
                "/api/v1/settings/persistence",
                json={"persistence_mode": "local"},
            )
            assert enabled.status_code == 200
            assert application.state.conversation_database is not None
            assert database_path.is_file()

            disabled = await client.put(
                "/api/v1/settings/persistence",
                json={"persistence_mode": "ephemeral"},
            )
            assert disabled.status_code == 200
            assert application.state.conversation_database is None
            assert database_path.is_file()
            return enabled.json(), disabled.json()

    enabled, disabled = asyncio.run(switch_modes())
    assert enabled == {
        "persistence_mode": "local",
        "configuration_source": "saved",
        "change_requires_restart": False,
        "local_history_available": True,
    }
    assert disabled["persistence_mode"] == "ephemeral"
    assert disabled["configuration_source"] == "saved"
    assert disabled["local_history_available"] is True
    assert (tmp_path / "settings.json").is_file()
    application.state.persistence_manager.close()

    restarted = _create_app(tmp_path, database_path=database_path)
    try:

        async def verify_and_reenable() -> tuple[dict[str, object], int]:
            transport = ASGITransport(app=restarted)
            async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
                payload = await _settings(client)
                enabled_again = await client.put(
                    "/api/v1/settings/persistence",
                    json={"persistence_mode": "local"},
                )
                return payload, enabled_again.status_code

        payload, enabled_again_status = asyncio.run(verify_and_reenable())
        assert payload["persistence_mode"] == "ephemeral"
        assert payload["configuration_source"] == "saved"
        assert restarted.state.conversation_database is not None
        assert enabled_again_status == 200
    finally:
        restarted.state.persistence_manager.close()


def test_active_generation_blocks_mode_changes(tmp_path: Path) -> None:
    application = _create_app(tmp_path)
    service = application.state.conversation_service
    try:
        session = asyncio.run(service.create_conversation())
        service.stream_reply(
            conversation_id=session.conversation.id,
            content="Still generating",
        )

        async def update_settings() -> int:
            transport = ASGITransport(app=application)
            async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
                response = await client.put(
                    "/api/v1/settings/persistence",
                    json={"persistence_mode": "local"},
                )
                return response.status_code

        assert asyncio.run(update_settings()) == 409
        assert application.state.persistence_mode == "ephemeral"
        assert application.state.conversation_database is None
        session.conversation.cancel_active_turn()
    finally:
        application.state.persistence_manager.close()


def test_database_initialization_failure_keeps_previous_mode(tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("blocker", encoding="utf-8")
    application = _create_app(tmp_path, database_path=blocker / "history.sqlite3")
    try:

        async def attempt_switch() -> tuple[int, dict[str, object]]:
            transport = ASGITransport(app=application)
            async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
                response = await client.put(
                    "/api/v1/settings/persistence",
                    json={"persistence_mode": "local"},
                )
                return response.status_code, await _settings(client)

        status_code, status = asyncio.run(attempt_switch())
        assert status_code == 503
        assert status["persistence_mode"] == "ephemeral"
        assert status["configuration_source"] == "default"
        assert not (tmp_path / "settings.json").exists()
        assert application.state.conversation_database is None
    finally:
        application.state.persistence_manager.close()


def test_enabling_history_migrates_sessions_and_disabling_stops_future_writes(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "history.sqlite3"
    application = _create_app(tmp_path, database_path=database_path)

    async def create_enable_disable_and_continue() -> tuple[str, tuple[object, ...]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            assert created.status_code == 201
            conversation_id = created.json()["id"]

            first_turn = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Before enabling history"},
            )
            assert first_turn.status_code == 200
            assert "event: message.completed" in first_turn.text

            enabled = await client.put(
                "/api/v1/settings/persistence",
                json={"persistence_mode": "local"},
            )
            assert enabled.status_code == 200
            database = application.state.conversation_database
            assert database is not None
            before_disable = SQLiteConversationRepository(database).list()
            assert len(before_disable) == 1
            saved_messages = before_disable[0].messages
            assert [message.content for message in saved_messages] == [
                "Before enabling history",
                "OK",
            ]

            disabled = await client.put(
                "/api/v1/settings/persistence",
                json={"persistence_mode": "ephemeral"},
            )
            assert disabled.status_code == 200
            assert application.state.conversation_database is None
            assert database_path.is_file()

            second_turn = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "After disabling history"},
            )
            assert second_turn.status_code == 200
            assert "event: message.completed" in second_turn.text

            return conversation_id, saved_messages

    try:
        conversation_id, saved_messages = asyncio.run(create_enable_disable_and_continue())
        inspector = SQLiteDatabase(database_path)
        try:
            inspector.upgrade_schema()
            persisted = SQLiteConversationRepository(inspector).list()
        finally:
            inspector.close()
    finally:
        application.state.persistence_manager.close()

    assert len(persisted) == 1
    assert str(persisted[0].id) == conversation_id
    assert persisted[0].messages == saved_messages


def test_delete_local_history_removes_database_and_persists_ephemeral_mode(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "history.sqlite3"
    application = _create_app(tmp_path, database_path=database_path)

    async def create_and_delete() -> tuple[dict[str, object], dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            enabled = await client.put(
                "/api/v1/settings/persistence",
                json={"persistence_mode": "local"},
            )
            assert enabled.status_code == 200
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            turn = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "This should be removed"},
            )
            assert turn.status_code == 200
            assert database_path.is_file()

            deleted = await client.delete("/api/v1/settings/persistence/history")
            assert deleted.status_code == 200
            settings = await _settings(client)
            conversations = await client.get("/api/v1/conversations")
            assert conversations.status_code == 200
            assert conversations.json()["conversations"] == []
            return deleted.json(), settings

    try:
        result, settings = asyncio.run(create_and_delete())
        assert result == {
            "persistence_mode": "ephemeral",
            "configuration_source": "saved",
            "conversations_deleted": 1,
            "database_file_removed": True,
        }
        assert settings == {
            "persistence_mode": "ephemeral",
            "configuration_source": "saved",
            "change_requires_restart": False,
            "local_history_available": False,
        }
        assert not database_path.exists()
        assert not Path(f"{database_path}-wal").exists()
        assert not Path(f"{database_path}-shm").exists()
        assert application.state.conversation_database is None
        application.state.persistence_manager.close()

        restarted = _create_app(tmp_path, database_path=database_path)
        try:

            async def read_after_restart() -> dict[str, object]:
                transport = ASGITransport(app=restarted)
                async with AsyncClient(
                    transport=transport,
                    base_url="http://127.0.0.1",
                ) as client:
                    return await _settings(client)

            restarted_settings = asyncio.run(read_after_restart())
            assert restarted_settings["persistence_mode"] == "ephemeral"
            assert restarted_settings["configuration_source"] == "saved"
            assert not database_path.exists()
        finally:
            restarted.state.persistence_manager.close()
    finally:
        application.state.persistence_manager.close()


def test_delete_retained_database_while_history_is_already_ephemeral(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "history.sqlite3"
    application = _create_app(tmp_path, database_path=database_path)

    async def create_disable_and_delete() -> dict[str, object]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            await client.put(
                "/api/v1/settings/persistence",
                json={"persistence_mode": "local"},
            )
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Old local data"},
            )
            disabled = await client.put(
                "/api/v1/settings/persistence",
                json={"persistence_mode": "ephemeral"},
            )
            assert disabled.status_code == 200
            assert database_path.is_file()

            deleted = await client.delete("/api/v1/settings/persistence/history")
            assert deleted.status_code == 200
            return deleted.json()

    try:
        result = asyncio.run(create_disable_and_delete())
        assert result["persistence_mode"] == "ephemeral"
        assert result["conversations_deleted"] == 1
        assert result["database_file_removed"] is True
        assert not database_path.exists()
        assert application.state.persistence_manager.snapshot()["local_history_available"] is False
    finally:
        application.state.persistence_manager.close()


def test_delete_local_history_is_rejected_during_active_generation(tmp_path: Path) -> None:
    application = _create_app(tmp_path)
    service = application.state.conversation_service
    try:
        session = asyncio.run(service.create_conversation())
        service.stream_reply(
            conversation_id=session.conversation.id,
            content="Still generating",
        )

        async def delete_history() -> int:
            transport = ASGITransport(app=application)
            async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
                response = await client.delete("/api/v1/settings/persistence/history")
                return response.status_code

        assert asyncio.run(delete_history()) == 409
        assert application.state.persistence_mode == "ephemeral"
        session.conversation.cancel_active_turn()
    finally:
        application.state.persistence_manager.close()
