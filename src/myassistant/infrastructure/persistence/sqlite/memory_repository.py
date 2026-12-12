"""SQLite repository for user-approved memories, separate from chat history."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, func, select

from myassistant.domain.memory.entities import MemoryCategory, MemoryItem
from myassistant.infrastructure.persistence.sqlite.database import SQLiteDatabase
from myassistant.infrastructure.persistence.sqlite.models import MemoryRow


class SQLiteMemoryRepository:
    """Persist only memory records that passed the explicit-consent API boundary."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    def list(self) -> tuple[MemoryItem, ...]:
        """Read approved entries in most-recently-updated order."""
        with self._database.session_factory() as session:
            rows = session.scalars(select(MemoryRow).order_by(MemoryRow.updated_at.desc())).all()
            return tuple(_to_memory_item(row) for row in rows)

    def get(self, memory_id: UUID) -> MemoryItem | None:
        """Read one entry by its stable identifier."""
        with self._database.session_factory() as session:
            row = session.get(MemoryRow, str(memory_id))
            return _to_memory_item(row) if row is not None else None

    def save(self, memory: MemoryItem) -> None:
        """Insert a new memory or update an existing item without resetting consent."""
        with self._database.session_factory() as session, session.begin():
            row = session.get(MemoryRow, str(memory.id))
            if row is None:
                session.add(
                    MemoryRow(
                        id=str(memory.id),
                        content=memory.content,
                        category=memory.category.value,
                        created_at=memory.created_at,
                        updated_at=memory.updated_at,
                        consented_at=memory.consented_at,
                        provenance=memory.provenance,
                    )
                )
            else:
                row.content = memory.content
                row.category = memory.category.value
                row.updated_at = memory.updated_at

    def delete(self, memory_id: UUID) -> bool:
        """Delete one item and report whether a row was affected."""
        with self._database.session_factory() as session, session.begin():
            row = session.get(MemoryRow, str(memory_id))
            if row is None:
                return False
            session.delete(row)
            return True

    def delete_all(self) -> int:
        """Delete every saved memory and return the deleted row count."""
        with self._database.session_factory() as session, session.begin():
            count = session.scalar(select(func.count()).select_from(MemoryRow)) or 0
            session.execute(delete(MemoryRow))
            return int(count)


def _to_memory_item(row: MemoryRow) -> MemoryItem:
    """Convert a persistence row into an application-independent domain value."""
    return MemoryItem(
        id=UUID(row.id),
        content=row.content,
        category=MemoryCategory(row.category),
        created_at=_aware_datetime(row.created_at),
        updated_at=_aware_datetime(row.updated_at),
        consented_at=_aware_datetime(row.consented_at),
        provenance="user_confirmed",
    )


def _aware_datetime(value: datetime) -> datetime:
    """Restore UTC when SQLite returns a timezone-naive timestamp."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value
