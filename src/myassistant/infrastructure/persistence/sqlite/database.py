"""SQLite engine lifecycle and application-managed Alembic upgrades."""

import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.orm import sessionmaker

MIGRATIONS_DIRECTORY = Path(__file__).parent / "migrations"


class SQLiteDatabase:
    """Own a local SQLite engine and upgrade its schema before use."""

    def __init__(self, path: Path) -> None:
        self.path = path.expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        url = URL.create("sqlite", database=str(self.path))
        self.engine: Engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
        )
        event.listen(self.engine, "connect", _enable_foreign_keys)
        self.session_factory = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )

    def upgrade_schema(self) -> None:
        """Apply every pending migration to this database."""
        configuration = Config()
        configuration.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
        with self.engine.connect() as connection:
            configuration.attributes["connection"] = connection
            command.upgrade(configuration, "head")

    def close(self) -> None:
        """Release pooled SQLite connections."""
        self.engine.dispose()


def _enable_foreign_keys(
    connection: sqlite3.Connection,
    _connection_record: object,
) -> None:
    """Enable SQLite foreign-key enforcement for every connection."""
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
