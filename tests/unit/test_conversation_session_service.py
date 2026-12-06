"""Tests for ephemeral conversation session orchestration."""

import asyncio
from collections.abc import AsyncIterator, Sequence

import pytest

from myassistant.application.conversations.session_service import (
    ConversationBusyError,
    ConversationSessionService,
)
from myassistant.application.ports.llm_provider import ProviderChunk
from myassistant.domain.conversations.message import ChatMessage
from myassistant.domain.conversations.turn import TurnStatus
from myassistant.domain.models.available_model import AvailableModel


class FakeCatalog:
    def __init__(self) -> None:
        self.models = (AvailableModel(name="llama3.2:latest"),)

    async def list_models(self) -> tuple[AvailableModel, ...]:
        return self.models


class BlockingProvider:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.cancelled = False

    async def stream_chat(
        self,
        *,
        model: str,
        messages: Sequence[ChatMessage],
    ) -> AsyncIterator[ProviderChunk]:
        try:
            self.started.set()
            yield ProviderChunk(content="partial")
            await asyncio.Event().wait()
        finally:
            self.cancelled = True


def test_model_selection_accepts_implicit_latest_tag() -> None:
    provider = BlockingProvider()
    service = ConversationSessionService(
        model_catalog=FakeCatalog(),
        llm_provider=provider,
        default_model="llama3.2",
    )

    async def create() -> str:
        session = await service.create_conversation()
        return session.model

    assert asyncio.run(create()) == "llama3.2:latest"


def test_a_conversation_rejects_a_second_active_turn() -> None:
    provider = BlockingProvider()
    service = ConversationSessionService(
        model_catalog=FakeCatalog(),
        llm_provider=provider,
        default_model="llama3.2",
    )

    async def create_and_start() -> None:
        session = await service.create_conversation()
        service.stream_reply(conversation_id=session.conversation.id, content="First")
        with pytest.raises(ConversationBusyError):
            service.stream_reply(conversation_id=session.conversation.id, content="Second")
        session.conversation.cancel_active_turn()

    asyncio.run(create_and_start())


def test_cancelling_a_stream_marks_the_turn_cancelled() -> None:
    provider = BlockingProvider()
    service = ConversationSessionService(
        model_catalog=FakeCatalog(),
        llm_provider=provider,
        default_model="llama3.2",
    )

    async def run() -> None:
        session = await service.create_conversation()
        events = service.stream_reply(
            conversation_id=session.conversation.id,
            content="Please stop this response.",
        )

        async def consume() -> None:
            async for _ in events:
                pass

        task = asyncio.create_task(consume())
        await provider.started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert provider.cancelled
        assert session.conversation.active_turn is None
        assert session.conversation.turns[-1].status is TurnStatus.CANCELLED
        assert session.conversation.messages == ()

    asyncio.run(run())
