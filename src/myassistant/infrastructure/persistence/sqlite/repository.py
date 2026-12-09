"""SQLAlchemy-backed repository for opt-in local conversation history."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from myassistant.application.ports.conversation_repository import StoredConversation
from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.infrastructure.persistence.sqlite.database import SQLiteDatabase
from myassistant.infrastructure.persistence.sqlite.models import (
    ConversationMessageRow,
    ConversationRow,
)


class SQLiteConversationRepository:
    """Store completed conversation snapshots in a local SQLite database."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    def list(self) -> tuple[StoredConversation, ...]:
        """Load saved conversations and their messages in activity order."""
        with self._database.session_factory() as session:
            rows = session.scalars(
                select(ConversationRow)
                .options(selectinload(ConversationRow.messages))
                .order_by(ConversationRow.updated_at.desc())
            ).all()
            return tuple(_to_stored_conversation(row) for row in rows)

    def save(self, conversation: StoredConversation) -> None:
        """Atomically replace a conversation snapshot and its ordered messages."""
        with self._database.session_factory() as session, session.begin():
            conversation_id = str(conversation.id)
            row = session.get(ConversationRow, conversation_id)
            if row is None:
                row = ConversationRow(
                    id=conversation_id,
                    title=conversation.title,
                    model=conversation.model,
                    created_at=conversation.created_at,
                    updated_at=conversation.updated_at,
                )
                session.add(row)
            else:
                row.title = conversation.title
                row.model = conversation.model
                row.created_at = conversation.created_at
                row.updated_at = conversation.updated_at

            session.execute(
                delete(ConversationMessageRow).where(
                    ConversationMessageRow.conversation_id == conversation_id
                )
            )
            session.add_all(
                ConversationMessageRow(
                    conversation_id=conversation_id,
                    position=position,
                    role=message.role.value,
                    content=message.content,
                )
                for position, message in enumerate(conversation.messages)
            )

    def delete(self, conversation_id: UUID) -> None:
        """Delete a conversation and its messages in one transaction."""
        with self._database.session_factory() as session, session.begin():
            session.execute(
                delete(ConversationMessageRow).where(
                    ConversationMessageRow.conversation_id == str(conversation_id)
                )
            )
            session.execute(
                delete(ConversationRow).where(ConversationRow.id == str(conversation_id))
            )

    def delete_all(self) -> None:
        """Delete all saved conversations and messages atomically."""
        with self._database.session_factory() as session, session.begin():
            session.execute(delete(ConversationMessageRow))
            session.execute(delete(ConversationRow))


def _to_stored_conversation(row: ConversationRow) -> StoredConversation:
    """Convert SQLAlchemy rows to application-owned immutable values."""
    return StoredConversation(
        id=UUID(row.id),
        title=row.title,
        model=row.model,
        created_at=_aware_datetime(row.created_at),
        updated_at=_aware_datetime(row.updated_at),
        messages=tuple(
            ChatMessage(
                role=MessageRole(message.role),
                content=message.content,
            )
            for message in row.messages
        ),
    )


def _aware_datetime(value: datetime) -> datetime:
    """Restore UTC explicitly when SQLite returns a timezone-naive timestamp."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value
