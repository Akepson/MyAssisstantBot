"""End-to-end ASGI tests for streamed response cancellation."""

import asyncio
import json
from collections.abc import AsyncIterator, Sequence
from uuid import UUID

from starlette.types import Message, Scope

from myassistant.api.app import create_app
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.config.settings import Settings
from myassistant.domain.conversations.message import ChatMessage
from myassistant.domain.conversations.turn import TurnStatus
from myassistant.domain.models.available_model import AvailableModel


class FakeModelCatalog:
    async def list_models(self) -> tuple[AvailableModel, ...]:
        return (AvailableModel(name="llama3.2:latest"),)


class BlockingLLMProvider:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.cancelled = asyncio.Event()
        self.release = asyncio.Event()

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        try:
            self.started.set()
            yield ProviderChunk(content="partial")
            await self.release.wait()
            yield ProviderChunk(content="this should never be sent")
        finally:
            self.cancelled.set()


def test_http_disconnect_cancels_provider_and_releases_conversation_turn() -> None:
    async def run() -> None:
        provider = BlockingLLMProvider()
        application = create_app(
            model_catalog_provider=FakeModelCatalog(),
            llm_provider=provider,
            settings=Settings(_env_file=None, environment="test"),
        )
        service = application.state.conversation_service
        session = await service.create_conversation()
        conversation_id: UUID = session.conversation.id

        body = json.dumps({"content": "Please stop this response."}).encode("utf-8")
        request_body_sent = False
        disconnect = asyncio.Event()
        response_status: int | None = None
        response_chunks: list[bytes] = []

        async def receive() -> Message:
            nonlocal request_body_sent
            if not request_body_sent:
                request_body_sent = True
                return {
                    "type": "http.request",
                    "body": body,
                    "more_body": False,
                }
            await disconnect.wait()
            return {"type": "http.disconnect"}

        async def send(message: Message) -> None:
            nonlocal response_status
            if message["type"] == "http.response.start":
                response_status = message["status"]
            elif message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                response_chunks.append(chunk)
                if b"event: message.delta" in chunk:
                    disconnect.set()

        path = f"/api/v1/conversations/{conversation_id}/messages"
        scope: Scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "app": application,
            "state": {},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"host", b"127.0.0.1:8000"),
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("127.0.0.1", 8000),
        }

        await asyncio.wait_for(application(scope, receive, send), timeout=3)
        await asyncio.wait_for(provider.cancelled.wait(), timeout=1)

        session_after_disconnect = service.get_session(conversation_id)
        response_body = b"".join(response_chunks)

        assert response_status == 200
        assert provider.started.is_set()
        assert provider.cancelled.is_set()
        assert b"event: message.delta" in response_body
        assert b"event: message.completed" not in response_body
        assert session_after_disconnect.conversation.active_turn is None
        assert session_after_disconnect.conversation.turns[-1].status is TurnStatus.CANCELLED
        assert session_after_disconnect.conversation.messages == ()

    asyncio.run(run())
