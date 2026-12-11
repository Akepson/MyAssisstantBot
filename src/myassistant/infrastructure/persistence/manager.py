"""Runtime coordination for switching local conversation persistence safely."""

from pathlib import Path
from threading import RLock
from typing import Literal, TypedDict

from myassistant.application.conversations.session_service import (
    ConversationBusyError,
    ConversationSessionService,
)
from myassistant.config.persistence_preferences import (
    PersistenceMode,
    PersistencePreferencesStore,
)
from myassistant.infrastructure.persistence.sqlite.database import SQLiteDatabase
from myassistant.infrastructure.persistence.sqlite.repository import SQLiteConversationRepository


class PersistenceModeSnapshot(TypedDict):
    """Public, path-free view of the active persistence configuration."""

    persistence_mode: PersistenceMode
    configuration_source: Literal["saved", "environment", "default"]
    change_requires_restart: Literal[False]


class PersistenceModeChangeError(RuntimeError):
    """Raised when a new persistence mode cannot be activated safely."""


class PersistenceModeManager:
    """Own the active SQLite lifecycle and the persisted UI preference."""

    def __init__(
        self,
        *,
        service: ConversationSessionService,
        preferences: PersistencePreferencesStore,
        database_path: Path,
        mode: PersistenceMode,
        source: Literal["saved", "environment", "default"],
        database: SQLiteDatabase | None,
        repository: SQLiteConversationRepository | None,
    ) -> None:
        self._service = service
        self._preferences = preferences
        self._database_path = database_path.expanduser()
        self._mode = mode
        self._source = source
        self._database = database
        self._repository = repository
        self._lock = RLock()
        self._closed = False

    @property
    def database(self) -> SQLiteDatabase | None:
        """Return the currently active database handle for app lifecycle management."""
        with self._lock:
            return self._database

    def snapshot(self) -> PersistenceModeSnapshot:
        """Return the effective mode without disclosing user-specific file paths."""
        with self._lock:
            return {
                "persistence_mode": self._mode,
                "configuration_source": self._source,
                "change_requires_restart": False,
            }

    def change_mode(self, mode: PersistenceMode) -> PersistenceModeSnapshot:
        """Switch repositories and save the new preference only after preparation."""
        with self._lock:
            if self._closed:
                raise PersistenceModeChangeError("The persistence manager is closed.")
            if mode == self._mode:
                return self.snapshot()
            if self._service.has_active_generation():
                raise ConversationBusyError(
                    "Cannot change persistence while a model turn is active."
                )

            candidate_database: SQLiteDatabase | None = None
            candidate_repository: SQLiteConversationRepository | None = None
            if mode == "local":
                try:
                    candidate_database = SQLiteDatabase(self._database_path)
                    candidate_database.upgrade_schema()
                    candidate_repository = SQLiteConversationRepository(candidate_database)
                except Exception as exc:
                    if candidate_database is not None:
                        candidate_database.close()
                    raise PersistenceModeChangeError(
                        "The local conversation database could not be prepared."
                    ) from exc

            try:
                self._preferences.save(mode)
                self._service.configure_repository(candidate_repository)
            except ConversationBusyError:
                self._rollback_preference()
                if candidate_database is not None:
                    candidate_database.close()
                raise
            except Exception as exc:
                self._rollback_preference()
                if candidate_database is not None:
                    candidate_database.close()
                raise PersistenceModeChangeError(
                    "The local persistence setting could not be activated."
                ) from exc

            previous_database = self._database
            self._database = candidate_database
            self._repository = candidate_repository
            self._mode = mode
            self._source = "saved"
            if previous_database is not None:
                previous_database.close()
            return self.snapshot()

    def close(self) -> None:
        """Dispose the active database when the API process shuts down."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._database is not None:
                self._database.close()
                self._database = None

    def _rollback_preference(self) -> None:
        """Restore the prior source and mode when repository activation fails."""
        try:
            if self._source == "saved":
                self._preferences.save(self._mode)
            else:
                self._preferences.clear()
        except Exception:
            pass
