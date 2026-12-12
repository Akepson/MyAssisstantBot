"""Create an independent table for user-approved long-term memory."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_memory_items"
down_revision: str | None = "0001_conversation_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the memory item table and its activity index."""
    op.create_table(
        "memory_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provenance", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_memory_items_updated_at", "memory_items", ["updated_at"], unique=False
    )


def downgrade() -> None:
    """Remove the memory item table."""
    op.drop_index("ix_memory_items_updated_at", table_name="memory_items")
    op.drop_table("memory_items")
