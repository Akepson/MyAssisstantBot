"""Tests for bounded conversation context selection."""

import pytest

from myassistant.application.conversations.context import select_context
from myassistant.domain.conversations.message import ChatMessage, MessageRole


def message(role: MessageRole, content: str) -> ChatMessage:
    return ChatMessage(role=role, content=content)


def test_context_keeps_system_instruction_and_recent_messages() -> None:
    messages = [
        message(MessageRole.SYSTEM, "Be helpful."),
        message(MessageRole.USER, "First question"),
        message(MessageRole.ASSISTANT, "First answer"),
        message(MessageRole.USER, "Second question"),
        message(MessageRole.ASSISTANT, "Second answer"),
        message(MessageRole.USER, "Latest question"),
    ]

    context = select_context(messages, max_messages=4)

    assert context == (
        messages[0],
        messages[3],
        messages[4],
        messages[5],
    )


def test_context_without_system_message_keeps_latest_messages() -> None:
    messages = [
        message(MessageRole.USER, "First question"),
        message(MessageRole.ASSISTANT, "First answer"),
        message(MessageRole.USER, "Latest question"),
    ]

    context = select_context(messages, max_messages=2)

    assert context == tuple(messages[-2:])


def test_context_requires_latest_message_to_be_from_user() -> None:
    messages = [message(MessageRole.USER, "Hello"), message(MessageRole.ASSISTANT, "Hi")]

    with pytest.raises(ValueError, match="latest conversation message"):
        select_context(messages, max_messages=10)


def test_context_requires_a_minimum_window_size() -> None:
    with pytest.raises(ValueError, match="at least 2"):
        select_context([message(MessageRole.USER, "Hello")], max_messages=1)


def test_chat_message_rejects_empty_content() -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        ChatMessage(role=MessageRole.USER, content="  ")
