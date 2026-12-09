"""Tests for schema migrations and the SQLite conversation repository."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from myassistant.application.ports.conversation_repository import StoredConversation
from myassistant.domain.conversations.message import ChatMessage, MessageRole
from myassistant.infrastructure.persistence.sqlite.database import SQLiteDatabase
from myassistant.infrastructure.persistence.sqlite.repository import SQLiteConversationRepository


def test_sqlite_repository_migrates_saves_updates_and_deletes(tmp_path) -> None:
    database = SQLiteDatabase(tmp_path / "nested" / "history.sqlite3")
    try:
        database.upgrade_schema()
        database.upgrade_schema()
        repository = SQLiteConversationRepository(database)
        conversation_id = uuid4()
        created_at = datetime.now(UTC)
        first_snapshot = StoredConversation(
            id=conversation_id,
            title="Première version",
            model="llama3.2:latest",
            created_at=created_at,
            updated_at=created_at,
            messages=(
                ChatMessage(role=MessageRole.USER, content="Bonjour"),
                ChatMessage(role=MessageRole.ASSISTANT, content="Bonjour à toi."),
            ),
        )

        repository.save(first_snapshot)
        saved = repository.list()

        assert len(saved) == 1
        assert saved[0] == first_snapshot

        updated_at = created_at + timedelta(minutes=1)
        updated_snapshot = StoredConversation(
            id=conversation_id,
            title="Titre personnalisé",
            model="llama3.2:latest",
            created_at=created_at,
            updated_at=updated_at,
            messages=(
                ChatMessage(role=MessageRole.USER, content="Bonjour"),
                ChatMessage(role=MessageRole.ASSISTANT, content="Bonjour à toi."),
                ChatMessage(role=MessageRole.USER, content="Suite"),
                ChatMessage(role=MessageRole.ASSISTANT, content="Bien sûr."),
            ),
        )
        repository.save(updated_snapshot)

        assert repository.list() == (updated_snapshot,)

        second_snapshot = StoredConversation(
            id=uuid4(),
            title="Une autre discussion",
            model="llama3.2:latest",
            created_at=created_at,
            updated_at=updated_at,
            messages=(),
        )
        repository.save(second_snapshot)
        assert len(repository.list()) == 2

        repository.delete_all()
        assert repository.list() == ()

        repository.save(updated_snapshot)
        repository.delete(conversation_id)
        assert repository.list() == ()
    finally:
        database.close()
