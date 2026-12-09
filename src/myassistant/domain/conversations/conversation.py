"""In-memory conversation aggregate and turn lifecycle rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.domain.conversations.turn import Turn


class ConversationStateError(ValueError):
    """Raised when a conversation operation is not valid in its current state."""


@dataclass(slots=True)
class Conversation:
    """Own the committed message history and at most one active turn.

    An in-progress user message is kept on its Turn, not in committed history.
    This means failed or cancelled requests do not silently become part of context.
    """

    system_message: ChatMessage | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    _messages: list[ChatMessage] = field(default_factory=list, repr=False)
    _turns: list[Turn] = field(default_factory=list, repr=False)
    _active_turn: Turn | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.system_message is not None and self.system_message.role is not MessageRole.SYSTEM:
            raise ValueError("The conversation system message must have the system role.")

    @classmethod
    def restore(
        cls,
        *,
        conversation_id: UUID,
        created_at: datetime,
        updated_at: datetime,
        system_message: ChatMessage | None,
        messages: tuple[ChatMessage, ...],
    ) -> Conversation:
        """Rehydrate a conversation from its committed message history."""
        for position, message in enumerate(messages):
            expected_role = MessageRole.USER if position % 2 == 0 else MessageRole.ASSISTANT
            if message.role is not expected_role:
                raise ConversationStateError(
                    "Saved conversation messages must contain completed user/assistant pairs."
                )

        return cls(
            system_message=system_message,
            id=conversation_id,
            created_at=created_at,
            updated_at=updated_at,
            _messages=list(messages),
        )

    @property
    def messages(self) -> tuple[ChatMessage, ...]:
        """Return committed conversation messages in their original order."""
        return tuple(self._messages)

    @property
    def turns(self) -> tuple[Turn, ...]:
        """Return the turns created during this in-memory conversation."""
        return tuple(self._turns)

    @property
    def active_turn(self) -> Turn | None:
        """Return the active turn, if the assistant is currently responding."""
        return self._active_turn

    def start_turn(self, user_content: str) -> Turn:
        """Start a new turn without committing its user message to history yet."""
        if self._active_turn is not None:
            raise ConversationStateError("This conversation already has an active turn.")

        turn = Turn(
            user_message=ChatMessage(
                role=MessageRole.USER,
                content=user_content,
            )
        )
        self._active_turn = turn
        self._turns.append(turn)
        self._touch()
        return turn

    def messages_for_active_turn(self) -> tuple[ChatMessage, ...]:
        """Build provider context, including the current uncommitted user message."""
        if self._active_turn is None:
            raise ConversationStateError("There is no active turn to send to the model.")

        context: list[ChatMessage] = []
        if self.system_message is not None:
            context.append(self.system_message)
        context.extend(self._messages)
        context.append(self._active_turn.user_message)
        return tuple(context)

    def complete_active_turn(self, assistant_content: str) -> Turn:
        """Commit both messages only after the assistant response has completed."""
        turn = self._require_active_turn()
        assistant_message = ChatMessage(
            role=MessageRole.ASSISTANT,
            content=assistant_content,
        )
        turn.complete()
        self._messages.extend((turn.user_message, assistant_message))
        self._active_turn = None
        self._touch()
        return turn

    def fail_active_turn(self, error_code: str) -> Turn:
        """Record a failed turn but leave committed conversation history unchanged."""
        turn = self._require_active_turn()
        turn.fail(error_code)
        self._active_turn = None
        self._touch()
        return turn

    def cancel_active_turn(self) -> Turn:
        """Record cancellation without committing the unfinished user message."""
        turn = self._require_active_turn()
        turn.cancel()
        self._active_turn = None
        self._touch()
        return turn

    def _require_active_turn(self) -> Turn:
        if self._active_turn is None:
            raise ConversationStateError("There is no active turn to finish.")
        return self._active_turn

    def _touch(self) -> None:
        self.updated_at = datetime.now(UTC)
