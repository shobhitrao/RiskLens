"""Add watchlist_entries table for entity blocklist and allowlist management.

Revision ID: 0002_watchlist_entries
Revises: 0001_initial_schema
Create Date: 2026-12-18 23:55:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_watchlist_entries"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "watchlist_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("entity_type", sa.String(length=24), nullable=False),
        sa.Column("match_value", sa.String(length=160), nullable=False),
        sa.Column("display_value", sa.String(length=160), nullable=False),
        sa.Column("list_type", sa.String(length=16), nullable=False, server_default="block"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("entity_type", "match_value", name="uq_watchlist_entity_match"),
    )
    op.create_index("ix_watchlist_entries_id", "watchlist_entries", ["id"])
    op.create_index("ix_watchlist_entries_entity_type", "watchlist_entries", ["entity_type"])
    op.create_index("ix_watchlist_entries_match_value", "watchlist_entries", ["match_value"])
    op.create_index("ix_watchlist_entries_list_type", "watchlist_entries", ["list_type"])
    op.create_index("ix_watchlist_entries_is_active", "watchlist_entries", ["is_active"])


def downgrade() -> None:
    op.drop_table("watchlist_entries")
