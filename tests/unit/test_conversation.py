"""Tests for conversation history and turn state transitions."""

import pytest

from myassistant.domain.conversations.conversation import (
    Conversation,
    ConversationStateError,
)
from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.domain.conversations.turn import TurnStateError, TurnStatus


def system_message() -> ChatMessage:
    return ChatMessage(role=MessageRole.SYSTEM, content="Be helpful.")


def test_active_turn_is_added_to_context_without_being_committed() -> None:
    conversation = Conversation(system_message=system_message())
    first_turn = conversation.start_turn("First question")
    conversation.complete_active_turn("First answer")

    second_turn = conversation.start_turn("Follow-up question")
    context = conversation.messages_for_active_turn()

    assert first_turn.status is TurnStatus.COMPLETED
    assert context == (
        system_message(),
        ChatMessage(role=MessageRole.USER, content="First question"),
        ChatMessage(role=MessageRole.ASSISTANT, content="First answer"),
        ChatMessage(role=MessageRole.USER, content="Follow-up question"),
    )
    assert second_turn.status is TurnStatus.STREAMING
    assert len(conversation.messages) == 2


def test_completed_turn_commits_user_and_assistant_messages() -> None:
    conversation = Conversation(system_message=system_message())
    turn = conversation.start_turn("Hello")

    completed = conversation.complete_active_turn("Hello there!")

    assert completed is turn
    assert turn.status is TurnStatus.COMPLETED
    assert turn.finished_at is not None
    assert turn.error_code is None
    assert conversation.active_turn is None
    assert conversation.messages == (
        ChatMessage(role=MessageRole.USER, content="Hello"),
        ChatMessage(role=MessageRole.ASSISTANT, content="Hello there!"),
    )


def test_failed_turn_is_recorded_but_not_committed_to_history() -> None:
    conversation = Conversation(system_message=system_message())
    turn = conversation.start_turn("Please help")

    failed = conversation.fail_active_turn("provider_unavailable")

    assert failed is turn
    assert turn.status is TurnStatus.FAILED
    assert turn.error_code == "provider_unavailable"
    assert turn.finished_at is not None
    assert conversation.messages == ()
    assert conversation.active_turn is None


def test_cancelled_turn_is_recorded_but_not_committed_to_history() -> None:
    conversation = Conversation(system_message=system_message())
    turn = conversation.start_turn("Stop this request")

    cancelled = conversation.cancel_active_turn()

    assert cancelled is turn
    assert turn.status is TurnStatus.CANCELLED
    assert turn.finished_at is not None
    assert conversation.messages == ()
    assert conversation.active_turn is None


def test_conversation_rejects_a_second_active_turn() -> None:
    conversation = Conversation()
    conversation.start_turn("First request")

    with pytest.raises(ConversationStateError, match="already has an active turn"):
        conversation.start_turn("Second request")


def test_conversation_requires_an_active_turn_before_building_context() -> None:
    conversation = Conversation()

    with pytest.raises(ConversationStateError, match="no active turn"):
        conversation.messages_for_active_turn()


def test_conversation_requires_an_active_turn_before_finishing() -> None:
    conversation = Conversation()

    with pytest.raises(ConversationStateError, match="no active turn"):
        conversation.complete_active_turn("An answer")


def test_turn_cannot_be_completed_twice() -> None:
    conversation = Conversation()
    turn = conversation.start_turn("Hello")
    conversation.complete_active_turn("Hi")

    with pytest.raises(TurnStateError, match="already completed"):
        turn.complete()


def test_conversation_rejects_a_non_system_instruction() -> None:
    with pytest.raises(ValueError, match="system role"):
        Conversation(
            system_message=ChatMessage(
                role=MessageRole.USER,
                content="This is not a system message.",
            )
        )
