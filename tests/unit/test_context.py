"""Tests for bounded conversation context selection."""

import pytest

from myassistant.application.conversations.context import (
    ContextBudgetExceeded,
    estimate_context_tokens,
    estimate_message_tokens,
    select_context,
)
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


def test_message_token_estimate_accounts_for_utf8_and_framing() -> None:
    message_value = message(MessageRole.USER, "é🙂")

    assert estimate_message_tokens(message_value) == 10
    assert estimate_context_tokens((message_value,)) == 10


def test_token_budget_preserves_system_and_latest_user_and_trims_old_history() -> None:
    system = message(MessageRole.SYSTEM, "Be helpful.")
    old_user = message(MessageRole.USER, "x" * 900)
    recent_assistant = message(MessageRole.ASSISTANT, "y" * 900)
    latest = message(MessageRole.USER, "z" * 30)
    messages = (system, old_user, recent_assistant, latest)

    context = select_context(messages, max_messages=10, max_tokens=384)

    assert context == (system, recent_assistant, latest)
    assert estimate_context_tokens(context) <= 384


def test_token_budget_preserves_latest_user_without_a_system_message() -> None:
    old = message(MessageRole.ASSISTANT, "old " * 300)
    latest = message(MessageRole.USER, "continue")
    context = select_context((old, latest), max_messages=10, max_tokens=40)

    assert context == (latest,)


def test_token_budget_fails_when_required_messages_do_not_fit() -> None:
    messages = (
        message(MessageRole.SYSTEM, "s" * 600),
        message(MessageRole.USER, "u" * 600),
    )

    with pytest.raises(ContextBudgetExceeded, match="exceed the token budget"):
        select_context(messages, max_messages=10, max_tokens=384)


def test_token_budget_must_be_positive() -> None:
    with pytest.raises(ValueError, match="max_tokens"):
        select_context([message(MessageRole.USER, "Hello")], max_messages=2, max_tokens=0)
