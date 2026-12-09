"""Alembic environment for programmatic SQLite schema upgrades."""

from alembic import context
from sqlalchemy.engine import Connection

from myassistant.infrastructure.persistence.sqlite.models import Base

target_metadata = Base.metadata


def run_migrations_online() -> None:
    """Run migrations on the connection opened by SQLiteDatabase."""
    connection = context.config.attributes.get("connection")
    if not isinstance(connection, Connection):
        raise RuntimeError("SQLite migrations require an application-managed connection.")

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
