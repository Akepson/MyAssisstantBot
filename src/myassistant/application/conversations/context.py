"""Token-aware conversation context selection."""

from collections.abc import Sequence

from myassistant.domain.conversations.message import ChatMessage, MessageRole


class ContextBudgetExceeded(ValueError):
    """Raised when the required system and latest user messages do not fit."""


def estimate_message_tokens(message: ChatMessage) -> int:
    """Estimate message tokens from UTF-8 bytes plus role/framing overhead.

    This deliberately avoids claiming tokenizer-exact counts. Three UTF-8 bytes
    per estimated token is a conservative, provider-neutral approximation for
    ordinary text, with additional room for message framing.
    """
    byte_length = len(message.content.encode("utf-8"))
    return 8 + max(1, (byte_length + 2) // 3)


def estimate_context_tokens(messages: Sequence[ChatMessage]) -> int:
    """Return the sum of the per-message token estimates."""
    return sum(estimate_message_tokens(message) for message in messages)


def select_context(
    messages: Sequence[ChatMessage],
    *,
    max_messages: int,
    max_tokens: int | None = None,
) -> tuple[ChatMessage, ...]:
    """Keep the original system instruction and newest messages within both bounds.

    The first system instruction and latest user message are mandatory. Older
    conversational messages are retained as a contiguous suffix, newest first,
    until either the message-count or estimated-token budget is exhausted.
    """
    if max_messages < 2:
        raise ValueError("max_messages must be at least 2.")
    if max_tokens is not None and max_tokens < 1:
        raise ValueError("max_tokens must be greater than 0.")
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
    recent_limit = max_messages - (1 if system_message is not None else 0)
    candidates = conversation_messages[-recent_limit:]

    if max_tokens is None:
        if system_message is None:
            return candidates
        return (system_message, *candidates)

    required_tokens = estimate_message_tokens(candidates[-1])
    if system_message is not None:
        required_tokens += estimate_message_tokens(system_message)
    if required_tokens > max_tokens:
        raise ContextBudgetExceeded(
            "The system instruction and latest user message exceed the token budget."
        )

    selected = [candidates[-1]]
    used_tokens = estimate_message_tokens(candidates[-1])
    for message in reversed(candidates[:-1]):
        message_tokens = estimate_message_tokens(message)
        if (
            used_tokens
            + message_tokens
            + (estimate_message_tokens(system_message) if system_message is not None else 0)
            > max_tokens
        ):
            break
        selected.append(message)
        used_tokens += message_tokens

    selected.reverse()
    if system_message is None:
        return tuple(selected)
    return (system_message, *selected)
