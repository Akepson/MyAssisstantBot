"""Context-window helpers for keeping requests within a predictable bound."""

from collections.abc import Sequence

from myassistant.domain.conversations.message import ChatMessage, MessageRole


def select_context(
    messages: Sequence[ChatMessage],
    *,
    max_messages: int,
) -> tuple[ChatMessage, ...]:
    """Keep the original system instruction and the most recent conversation turns.

    This is a message-count limit, not a token counter. A later context-budgeting
    layer can add provider-aware token estimates without changing the use case.
    """
    if max_messages < 2:
        raise ValueError("max_messages must be at least 2.")
    if not messages:
        raise ValueError("A conversation must contain at least one message.")
    if messages[-1].role is not MessageRole.USER:
        raise ValueError("The latest conversation message must come from the user.")

    system_message = next(
        (message for message in messages if message.role is MessageRole.SYSTEM),
        None,
    )
    conversation_messages = tuple(
        message for message in messages if message.role is not MessageRole.SYSTEM
    )

    if system_message is None:
        return conversation_messages[-max_messages:]

    recent_limit = max_messages - 1
    return (system_message, *conversation_messages[-recent_limit:])
