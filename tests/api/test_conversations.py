"""Contract tests for ephemeral conversation and SSE endpoints."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient

from myassistant.api.app import create_app
from myassistant.application.ports.errors import LLMProviderError
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.config.settings import Settings
from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.domain.conversations.turn import TurnStatus
from myassistant.domain.models.available_model import AvailableModel


class FakeModelCatalog:
    def __init__(
        self,
        models: Sequence[AvailableModel] = (),
        error: LLMProviderError | None = None,
    ) -> None:
        self.models = tuple(models)
        self.error = error

    async def list_models(self) -> tuple[AvailableModel, ...]:
        if self.error is not None:
            raise self.error
        return self.models


class FakeLLMProvider:
    def __init__(
        self,
        chunks: Sequence[str] = ("Bonjour", " !"),
        error: LLMProviderError | None = None,
    ) -> None:
        self.chunks = tuple(chunks)
        self.error = error
        self.received_messages: list[tuple[ChatMessage, ...]] = []

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        self.received_messages.append(tuple(messages))
        for chunk in self.chunks:
            yield ProviderChunk(content=chunk)
        if self.error is not None:
            raise self.error


def _create_app(
    *,
    model_catalog_provider: FakeModelCatalog,
    llm_provider: FakeLLMProvider,
    settings: Settings | None = None,
):
    active_settings = settings or Settings(
        _env_file=None,
        default_model="llama3.2",
        environment="test",
    )
    return create_app(
        model_catalog_provider=model_catalog_provider,
        llm_provider=llm_provider,
        settings=active_settings,
    )


def test_create_conversation_and_stream_multiple_messages() -> None:
    llm = FakeLLMProvider()
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=llm,
    )

    async def run() -> tuple[dict[str, object], str, str]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            assert created.status_code == 201
            conversation = created.json()
            conversation_id = conversation["id"]

            first = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Bonjour"},
            )
            assert first.status_code == 200
            assert first.headers["content-type"].startswith("text/event-stream")
            assert "event: message.started\ndata: " in first.text
            assert "event: message.delta\ndata: " in first.text
            assert "event: message.completed\ndata: " in first.text
            assert "\n\n" in first.text
            assert '"content": "Bonjour !"' in first.text

            second = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Et ensuite ?"},
            )
            assert second.status_code == 200
            return conversation, first.text, second.text

    conversation, first_stream, second_stream = asyncio.run(run())

    assert conversation["model"] == "llama3.2:latest"
    assert '"content": "Bonjour !"' in first_stream
    assert "message.completed" in second_stream
    assert len(llm.received_messages) == 2
    assert llm.received_messages[0][-1] == ChatMessage(
        role=MessageRole.USER,
        content="Bonjour",
    )
    assert llm.received_messages[1][-3:] == (
        ChatMessage(role=MessageRole.USER, content="Bonjour"),
        ChatMessage(role=MessageRole.ASSISTANT, content="Bonjour !"),
        ChatMessage(role=MessageRole.USER, content="Et ensuite ?"),
    )
    assert llm.received_messages[1][0].role is MessageRole.SYSTEM




class RetryOnceLLMProvider:
    """Fail the first connection before output, then return a normal response."""

    def __init__(self) -> None:
        self.calls = 0

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        self.calls += 1
        if self.calls == 1:
            raise LLMProviderError(
                code="provider_unavailable",
                public_message="Ollama is temporarily unavailable.",
                retryable=True,
            )
        yield ProviderChunk(content="Recovered response")


def test_sse_reports_transient_retry_and_streams_the_recovered_response() -> None:
    provider = RetryOnceLLMProvider()
    application = create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=provider,
        settings=Settings(
            _env_file=None,
            environment="test",
            max_retries=1,
            retry_base_delay_seconds=0.001,
        ),
    )

    async def run() -> tuple[str, str]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            response = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Please recover this request."},
            )
            return conversation_id, response.text

    try:
        conversation_id, body = asyncio.run(run())
        assert provider.calls == 2
        assert "event: message.retrying" in body
        assert '"attempt": 2' in body
        assert "event: message.completed" in body
        assert '"content": "Recovered response"' in body
        session = application.state.conversation_service.get_session(UUID(conversation_id))
        assert [message.content for message in session.conversation.messages] == [
            "Please recover this request.",
            "Recovered response",
        ]
    finally:
        application.state.persistence_manager.close()




def test_sse_marks_exhausted_transient_failure_as_retryable() -> None:
    provider = RetryOnceLLMProvider()
    application = create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=provider,
        settings=Settings(
            _env_file=None,
            environment="test",
            max_retries=0,
        ),
    )

    async def run() -> tuple[str, str]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            response = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Keep this request available to retry."},
            )
            return conversation_id, response.text

    try:
        conversation_id, body = asyncio.run(run())
        assert provider.calls == 1
        assert "event: message.failed" in body
        assert '"retryable": true' in body
        session = application.state.conversation_service.get_session(UUID(conversation_id))
        assert session.conversation.messages == ()
    finally:
        application.state.persistence_manager.close()

def test_create_conversation_rejects_a_model_that_is_not_installed() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="qwen2.5:latest"),)),
        llm_provider=FakeLLMProvider(),
    )

    async def run() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            response = await client.post("/api/v1/conversations", json={"model": "llama3.2"})
        return response.status_code, response.json()

    status_code, payload = asyncio.run(run())

    assert status_code == 422
    assert payload["detail"]["code"] == "model_not_found"


def test_create_conversation_maps_catalogue_unavailability_to_503() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog(
            error=LLMProviderError(
                code="provider_unavailable",
                public_message="Ollama is not available.",
            )
        ),
        llm_provider=FakeLLMProvider(),
    )

    async def run() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            response = await client.post("/api/v1/conversations", json={})
        return response.status_code, response.json()

    status_code, payload = asyncio.run(run())

    assert status_code == 503
    assert payload["detail"]["message"] == "Ollama is not available."


def test_message_for_unknown_conversation_returns_404() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
    )

    async def run() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            response = await client.post(
                f"/api/v1/conversations/{uuid4()}/messages",
                json={"content": "Hello"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(run())

    assert status_code == 404
    assert payload["detail"]["code"] == "conversation_not_found"


def test_failed_model_turn_is_not_committed_to_conversation_history() -> None:
    llm = FakeLLMProvider(
        chunks=(),
        error=LLMProviderError(
            code="provider_error",
            public_message="Ollama returned a generation error.",
        ),
    )
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=llm,
    )
    service = application.state.conversation_service

    async def run() -> tuple[str, int, str]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            response = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "This request should fail."},
            )
            return conversation_id, response.status_code, response.text

    conversation_id, status_code, body = asyncio.run(run())
    session = service.get_session(UUID(conversation_id))

    assert status_code == 200
    assert "event: message.failed" in body
    assert session.conversation.messages == ()
    assert session.conversation.turns[-1].status is TurnStatus.FAILED


def test_delete_conversation_removes_the_ephemeral_session() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
    )

    async def run() -> tuple[int, int]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            deleted = await client.delete(f"/api/v1/conversations/{conversation_id}")
            missing = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "This session is gone."},
            )
            return deleted.status_code, missing.status_code

    delete_status, follow_up_status = asyncio.run(run())

    assert delete_status == 204
    assert follow_up_status == 404


def test_second_message_is_rejected_while_a_turn_is_active() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
    )
    service = application.state.conversation_service

    async def run() -> tuple[int, str]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = UUID(created.json()["id"])
            service.stream_reply(conversation_id=conversation_id, content="Still working")
            response = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "A competing message"},
            )
            service.get_session(conversation_id).conversation.cancel_active_turn()
            return response.status_code, response.json()["detail"]["code"]

    status_code, error_code = asyncio.run(run())

    assert status_code == 409
    assert error_code == "conversation_busy"


def test_conversation_list_and_detail_expose_temporary_history() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
    )

    async def run() -> tuple[dict[str, object], dict[str, object], int, int]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post(
                "/api/v1/conversations",
                json={"model": "llama3.2:latest"},
            )
            assert created.status_code == 201
            conversation_id = created.json()["id"]

            before = await client.get("/api/v1/conversations")
            assert before.status_code == 200
            assert len(before.json()["conversations"]) == 1
            assert before.json()["conversations"][0]["title"] == "Nouvelle discussion"

            streamed = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Prépare mon plan de travail"},
            )
            assert streamed.status_code == 200

            listing = await client.get("/api/v1/conversations")
            detail = await client.get(f"/api/v1/conversations/{conversation_id}")
            deleted = await client.delete(f"/api/v1/conversations/{conversation_id}")
            after_delete = await client.get("/api/v1/conversations")

            return (
                listing.json(),
                detail.json(),
                deleted.status_code,
                len(after_delete.json()["conversations"]),
            )

    listing, detail, delete_status, remaining = asyncio.run(run())

    summary = listing["conversations"][0]
    assert summary["title"] == "Prépare mon plan de travail"
    assert summary["model"] == "llama3.2:latest"
    assert summary["message_count"] == 2
    assert summary["is_active"] is False
    assert detail["id"] == summary["id"]
    assert detail["messages"] == [
        {"role": "user", "content": "Prépare mon plan de travail"},
        {"role": "assistant", "content": "Bonjour !"},
    ]
    assert delete_status == 204
    assert remaining == 0


def test_get_unknown_conversation_returns_404() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog(),
        llm_provider=FakeLLMProvider(),
    )

    async def run() -> tuple[int, dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            response = await client.get(f"/api/v1/conversations/{uuid4()}")
            return response.status_code, response.json()

    status_code, payload = asyncio.run(run())

    assert status_code == 404
    assert payload["detail"]["code"] == "conversation_not_found"


def test_rename_conversation_updates_list_and_detail() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
    )

    async def run() -> tuple[dict[str, object], dict[str, object]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            renamed = await client.patch(
                f"/api/v1/conversations/{conversation_id}",
                json={"title": "  Revue\tdu projet Akepson  "},
            )
            assert renamed.status_code == 200
            listing = await client.get("/api/v1/conversations")
            detail = await client.get(f"/api/v1/conversations/{conversation_id}")
            return listing.json(), detail.json()

    listing, detail = asyncio.run(run())

    assert listing["conversations"][0]["title"] == "Revue du projet Akepson"
    assert detail["title"] == "Revue du projet Akepson"


def test_rename_conversation_rejects_blank_title_and_unknown_id() -> None:
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
    )

    async def run() -> tuple[int, int]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            invalid = await client.patch(
                f"/api/v1/conversations/{conversation_id}",
                json={"title": "  \n "},
            )
            missing = await client.patch(
                f"/api/v1/conversations/{uuid4()}",
                json={"title": "A valid title"},
            )
            return invalid.status_code, missing.status_code

    invalid_status, missing_status = asyncio.run(run())

    assert invalid_status == 422
    assert missing_status == 404


def test_local_history_is_restored_after_api_restart(tmp_path) -> None:
    database_path = tmp_path / "history" / "assistant.sqlite3"
    settings = Settings(
        _env_file=None,
        default_model="llama3.2",
        environment="test",
        persistence_mode="local",
        database_path=database_path,
    )
    first_application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )

    async def create_saved_conversation() -> str:
        transport = ASGITransport(app=first_application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            streamed = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Prépare le prochain jalon"},
            )
            assert streamed.status_code == 200
            renamed = await client.patch(
                f"/api/v1/conversations/{conversation_id}",
                json={"title": "Roadmap locale"},
            )
            assert renamed.status_code == 200
            return conversation_id

    conversation_id = asyncio.run(create_saved_conversation())
    assert database_path.is_file()

    second_application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )

    async def read_restored_conversation() -> tuple[dict[str, object], dict[str, object]]:
        transport = ASGITransport(app=second_application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            listing = await client.get("/api/v1/conversations")
            detail = await client.get(f"/api/v1/conversations/{conversation_id}")
            return listing.json(), detail.json()

    listing, detail = asyncio.run(read_restored_conversation())

    assert listing["conversations"][0]["id"] == conversation_id
    assert listing["conversations"][0]["title"] == "Roadmap locale"
    assert detail["messages"] == [
        {"role": "user", "content": "Prépare le prochain jalon"},
        {"role": "assistant", "content": "Bonjour !"},
    ]

    async def delete_restored_conversation() -> int:
        transport = ASGITransport(app=second_application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            deleted = await client.delete(f"/api/v1/conversations/{conversation_id}")
            return deleted.status_code

    assert asyncio.run(delete_restored_conversation()) == 204

    third_application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )
    assert third_application.state.conversation_service.list_conversations() == ()


def test_failed_turn_is_not_written_to_local_history(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        default_model="llama3.2",
        environment="test",
        persistence_mode="local",
        database_path=tmp_path / "history.sqlite3",
    )
    failure = LLMProviderError(
        code="provider_error",
        public_message="The model failed.",
    )
    first_application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(chunks=(), error=failure),
        settings=settings,
    )

    async def send_failed_turn() -> str:
        transport = ASGITransport(app=first_application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            response = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Cette demande ne doit pas être enregistrée."},
            )
            assert "event: message.failed" in response.text
            return conversation_id

    conversation_id = asyncio.run(send_failed_turn())
    restored_application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )
    session = restored_application.state.conversation_service.get_session(UUID(conversation_id))

    assert session.title == "Nouvelle discussion"
    assert session.conversation.messages == ()


def test_ephemeral_mode_does_not_create_the_configured_database_path(tmp_path) -> None:
    database_path = tmp_path / "must-not-exist" / "history.sqlite3"
    settings = Settings(
        _env_file=None,
        default_model="llama3.2",
        environment="test",
        persistence_mode="ephemeral",
        database_path=database_path,
    )
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )

    async def create_conversation() -> None:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            response = await client.post("/api/v1/conversations", json={})
            assert response.status_code == 201

    asyncio.run(create_conversation())

    assert not database_path.exists()
    assert not database_path.parent.exists()


def test_conversation_exports_download_versioned_json(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        default_model="llama3.2",
        environment="test",
        persistence_mode="local",
        database_path=tmp_path / "history.sqlite3",
    )
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )

    async def create_and_export() -> tuple[str, object, object]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = created.json()["id"]
            streamed = await client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"content": "Exporter cette discussion"},
            )
            assert streamed.status_code == 200
            renamed = await client.patch(
                f"/api/v1/conversations/{conversation_id}",
                json={"title": "Export de test"},
            )
            assert renamed.status_code == 200

            all_export = await client.get("/api/v1/conversations/export")
            one_export = await client.get(f"/api/v1/conversations/{conversation_id}/export")
            missing_export = await client.get(f"/api/v1/conversations/{uuid4()}/export")
            return conversation_id, all_export, (one_export, missing_export)

    conversation_id, all_export, individual_results = asyncio.run(create_and_export())
    one_export, missing_export = individual_results

    assert all_export.status_code == 200
    assert all_export.headers["content-type"].startswith("application/json")
    assert all_export.headers["cache-control"] == "no-store"
    assert all_export.headers["content-disposition"] == (
        'attachment; filename="myassistant-conversations.json"'
    )
    document = all_export.json()
    assert document["format_version"] == 1
    assert len(document["conversations"]) == 1
    exported = document["conversations"][0]
    assert exported["id"] == conversation_id
    assert exported["title"] == "Export de test"
    assert exported["messages"] == [
        {"role": "user", "content": "Exporter cette discussion"},
        {"role": "assistant", "content": "Bonjour !"},
    ]

    assert one_export.status_code == 200
    assert one_export.headers["content-disposition"] == (
        f'attachment; filename="myassistant-conversation-{conversation_id}.json"'
    )
    assert one_export.json()["conversations"] == [exported]
    assert missing_export.status_code == 404


def test_delete_all_purges_memory_and_saved_history(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        default_model="llama3.2",
        environment="test",
        persistence_mode="local",
        database_path=tmp_path / "history.sqlite3",
    )
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )

    async def create_conversations_and_purge() -> tuple[int, list[dict[str, object]]]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            first = await client.post("/api/v1/conversations", json={})
            second = await client.post("/api/v1/conversations", json={})
            first_id = first.json()["id"]
            second_id = second.json()["id"]
            streamed = await client.post(
                f"/api/v1/conversations/{first_id}/messages",
                json={"content": "À conserver avant la purge"},
            )
            assert streamed.status_code == 200

            before = await client.get("/api/v1/conversations")
            assert len(before.json()["conversations"]) == 2

            deleted = await client.delete("/api/v1/conversations")
            after = await client.get("/api/v1/conversations")
            missing = await client.get(f"/api/v1/conversations/{first_id}")
            assert second_id != first_id
            return deleted.status_code, after.json()["conversations"] + [
                {"missing_status": missing.status_code}
            ]

    delete_status, after_state = asyncio.run(create_conversations_and_purge())
    assert delete_status == 204
    assert after_state == [{"missing_status": 404}]

    restored_application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )
    assert restored_application.state.conversation_service.list_conversations() == ()


def test_delete_all_rejects_an_active_turn_without_removing_sessions(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        default_model="llama3.2",
        environment="test",
        persistence_mode="local",
        database_path=tmp_path / "history.sqlite3",
    )
    application = _create_app(
        model_catalog_provider=FakeModelCatalog((AvailableModel(name="llama3.2:latest"),)),
        llm_provider=FakeLLMProvider(),
        settings=settings,
    )
    service = application.state.conversation_service

    async def reject_purge() -> tuple[int, int]:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            created = await client.post("/api/v1/conversations", json={})
            conversation_id = UUID(created.json()["id"])
            service.stream_reply(
                conversation_id=conversation_id,
                content="This generation is still active",
            )
            response = await client.delete("/api/v1/conversations")
            count = len(service.list_conversations())
            service.get_session(conversation_id).conversation.cancel_active_turn()
            return response.status_code, count

    status_code, remaining = asyncio.run(reject_purge())

    assert status_code == 409
    assert remaining == 1
