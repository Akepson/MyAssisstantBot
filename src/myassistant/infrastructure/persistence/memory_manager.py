"""Lazy lifecycle manager for the separate long-term memory SQLite file."""

from pathlib import Path
from threading import RLock
from uuid import UUID

from myassistant.domain.memory.entities import MemoryCategory, MemoryItem
from myassistant.infrastructure.persistence.sqlite.database import SQLiteDatabase
from myassistant.infrastructure.persistence.sqlite.memory_repository import SQLiteMemoryRepository


class MemoryStoreError(RuntimeError):
    """Raised when the local memory store cannot be read or changed safely."""


class MemoryNotFoundError(LookupError):
    """Raised when a requested memory item does not exist."""


class MemoryStoreManager:
    """Provide lazy, explicit-consent memory storage independent of chat history."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path.expanduser()
        self._database: SQLiteDatabase | None = None
        self._repository: SQLiteMemoryRepository | None = None
        self._lock = RLock()
        self._closed = False

    @property
    def database_available(self) -> bool:
        """Report file availability without disclosing its path."""
        with self._lock:
            return self._database is not None or (
                self._database_path.is_file() and not self._database_path.is_symlink()
            )

    def list(self) -> tuple[MemoryItem, ...]:
        """Return saved memories without creating a database on an empty install."""
        with self._lock:
            if self._repository is None and not self._database_path.is_file():
                return ()
            return self._ensure_repository().list()

    def get(self, memory_id: UUID) -> MemoryItem | None:
        """Read an item when the memory database already exists."""
        with self._lock:
            if self._repository is None and not self._database_path.is_file():
                return None
            return self._ensure_repository().get(memory_id)

    def save(self, memory: MemoryItem) -> None:
        """Persist a memory value supplied through the explicit-consent application flow."""
        with self._lock:
            self._ensure_repository().save(memory)

    def delete(self, memory_id: UUID) -> bool:
        """Delete one saved memory item without touching chat history."""
        with self._lock:
            if self._repository is None and not self._database_path.is_file():
                return False
            return self._ensure_repository().delete(memory_id)

    def delete_all(self) -> int:
        """Delete memory rows while retaining the separate database file."""
        with self._lock:
            if self._repository is None and not self._database_path.is_file():
                return 0
            return self._ensure_repository().delete_all()

    def create_memory(self, content: str, category: MemoryCategory) -> MemoryItem:
        """Create and persist one item after the API has validated user consent."""
        with self._lock:
            memory = MemoryItem.create(content, category)
            self._ensure_repository().save(memory)
            return memory

    def update_memory(
        self,
        memory_id: UUID,
        content: str,
        category: MemoryCategory,
    ) -> MemoryItem:
        """Edit an approved item while retaining its original consent provenance."""
        with self._lock:
            repository = self._ensure_repository()
            existing = repository.get(memory_id)
            if existing is None:
                raise MemoryNotFoundError("Memory item was not found.")
            updated = existing.revise(content, category)
            repository.save(updated)
            return updated

    def delete_all_memories(self) -> tuple[int, bool]:
        """Remove every memory record and its SQLite file and sidecar journals."""
        with self._lock:
            self._validate_database_path()
            if self._repository is None and not self._database_path.is_file():
                return 0, True
            deleted = self._ensure_repository().delete_all()
            self._close_database()
            files = self._database_files()
            try:
                for item in files:
                    item.unlink(missing_ok=True)
            except OSError as exc:
                raise MemoryStoreError(
                    "Memory entries were cleared, but the memory database "
                    "file could not be removed."
                ) from exc
            return deleted, not any(item.exists() for item in files)

    def close(self) -> None:
        """Close the optional memory database during API shutdown."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._close_database()

    def _ensure_repository(self) -> SQLiteMemoryRepository:
        """Open and migrate the separate database only when memory is first used."""
        if self._closed:
            raise MemoryStoreError("The memory store is closed.")
        if self._repository is None:
            self._validate_database_path()
            database: SQLiteDatabase | None = None
            try:
                database = SQLiteDatabase(self._database_path)
                database.upgrade_schema()
            except Exception as exc:
                if database is not None:
                    database.close()
                raise MemoryStoreError("The local memory database could not be opened.") from exc
            self._database = database
            self._repository = SQLiteMemoryRepository(database)
        return self._repository

    def _validate_database_path(self) -> None:
        """Reject a symlink or non-file target before opening or removing it."""
        if self._database_path.is_symlink():
            raise MemoryStoreError("The local memory database path must not be a symbolic link.")
        if self._database_path.exists() and not self._database_path.is_file():
            raise MemoryStoreError("The local memory database path is not a regular file.")

    def _database_files(self) -> tuple[Path, ...]:
        return (
            self._database_path,
            Path(f"{self._database_path}-wal"),
            Path(f"{self._database_path}-shm"),
            Path(f"{self._database_path}-journal"),
        )

    def _close_database(self) -> None:
        if self._database is not None:
            self._database.close()
        self._database = None
        self._repository = None
