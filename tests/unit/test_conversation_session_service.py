"""Tests for ephemeral conversation session orchestration."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta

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


def _service() -> ConversationSessionService:
    return ConversationSessionService(
        model_catalog=FakeCatalog(),
        llm_provider=BlockingProvider(),
        default_model="llama3.2",
    )


def test_model_selection_accepts_implicit_latest_tag() -> None:
    service = _service()

    async def create() -> str:
        session = await service.create_conversation()
        return session.model

    assert asyncio.run(create()) == "llama3.2:latest"


def test_conversation_title_comes_from_first_message_and_is_normalized() -> None:
    service = _service()

    async def run() -> str:
        session = await service.create_conversation()
        service.stream_reply(
            conversation_id=session.conversation.id,
            content="  Planifie\n\t ma journée   avec trois priorités.  ",
        )
        title = session.title
        session.conversation.cancel_active_turn()
        return title

    assert asyncio.run(run()) == "Planifie ma journée avec trois priorités."


def test_conversation_title_is_truncated_to_a_readable_length() -> None:
    service = _service()
    long_message = "Construis une feuille de route détaillée pour le projet MyAssisstantBot"

    async def run() -> str:
        session = await service.create_conversation()
        service.stream_reply(
            conversation_id=session.conversation.id,
            content=long_message,
        )
        title = session.title
        session.conversation.cancel_active_turn()
        return title

    title = asyncio.run(run())

    assert len(title) <= 56
    assert title.endswith("…")


def test_manual_conversation_rename_normalizes_whitespace() -> None:
    service = _service()

    async def run() -> str:
        session = await service.create_conversation()
        renamed = service.rename_conversation(
            session.conversation.id,
            "  Réunion\n\tavec   l'équipe  ",
        )
        return renamed.title

    assert asyncio.run(run()) == "Réunion avec l'équipe"


def test_manual_conversation_rename_rejects_empty_and_overlong_titles() -> None:
    service = _service()

    async def run() -> None:
        session = await service.create_conversation()
        with pytest.raises(ValueError, match="cannot be empty"):
            service.rename_conversation(session.conversation.id, " \n\t ")
        with pytest.raises(ValueError, match="80 characters"):
            service.rename_conversation(session.conversation.id, "x" * 81)

    asyncio.run(run())


def test_conversation_list_is_ordered_by_recent_activity() -> None:
    service = _service()

    async def run() -> tuple[str, ...]:
        first = await service.create_conversation()
        second = await service.create_conversation()
        first.conversation.updated_at = datetime.now(UTC) - timedelta(minutes=10)
        second.conversation.updated_at = datetime.now(UTC)
        return (
            str(first.conversation.id),
            str(second.conversation.id),
            tuple(str(session.conversation.id) for session in service.list_conversations()),
        )

    first_id, second_id, ordered_ids = asyncio.run(run())

    assert ordered_ids == (second_id, first_id)


def test_a_conversation_rejects_a_second_active_turn() -> None:
    service = _service()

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
