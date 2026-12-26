"""Add workspace isolation, visibility, event_time, and immutable decision_snapshot fields.

Revision ID: 0003_phase1_isolation
Revises: 0002_watchlist_entries
Create Date: 2026-12-25 21:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_phase1_isolation"
down_revision: str | None = "0002_watchlist_entries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"))
    op.create_index("ix_users_workspace_id", "users", ["workspace_id"])

    op.add_column("transactions", sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"))
    op.add_column("transactions", sa.Column("visibility", sa.String(length=24), nullable=False, server_default="private"))
    op.add_column("transactions", sa.Column("event_time", sa.DateTime(timezone=True), nullable=True))
    op.add_column("transactions", sa.Column("ml_model_version", sa.String(length=64), nullable=True))
    op.add_column("transactions", sa.Column("scoring_mode", sa.String(length=24), nullable=False, server_default="post_payment"))
    op.add_column("transactions", sa.Column("decision_snapshot", sa.JSON(), nullable=True))
    op.create_index("ix_transactions_workspace_id", "transactions", ["workspace_id"])
    op.create_index("ix_transactions_visibility", "transactions", ["visibility"])
    op.create_index("ix_transactions_event_time", "transactions", ["event_time"])

    op.add_column("batch_jobs", sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"))
    op.add_column("batch_jobs", sa.Column("file_hash", sa.String(length=64), nullable=True))
    op.create_index("ix_batch_jobs_workspace_id", "batch_jobs", ["workspace_id"])
    op.create_index("ix_batch_jobs_file_hash", "batch_jobs", ["file_hash"])

    op.add_column("watchlist_entries", sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"))
    op.create_index("ix_watchlist_entries_workspace_id", "watchlist_entries", ["workspace_id"])
    with op.batch_alter_table("watchlist_entries") as batch_op:
        batch_op.drop_constraint("uq_watchlist_entity_match", type_="unique")
        batch_op.create_unique_constraint(
            "uq_watchlist_ws_entity_match",
            ["workspace_id", "entity_type", "match_value"],
        )


def downgrade() -> None:
    with op.batch_alter_table("watchlist_entries") as batch_op:
        batch_op.drop_constraint("uq_watchlist_ws_entity_match", type_="unique")
        batch_op.create_unique_constraint("uq_watchlist_entity_match", ["entity_type", "match_value"])
    op.drop_index("ix_watchlist_entries_workspace_id", table_name="watchlist_entries")
    op.drop_column("watchlist_entries", "workspace_id")

    op.drop_index("ix_batch_jobs_file_hash", table_name="batch_jobs")
    op.drop_index("ix_batch_jobs_workspace_id", table_name="batch_jobs")
    op.drop_column("batch_jobs", "file_hash")
    op.drop_column("batch_jobs", "workspace_id")

    op.drop_index("ix_transactions_event_time", table_name="transactions")
    op.drop_index("ix_transactions_visibility", table_name="transactions")
    op.drop_index("ix_transactions_workspace_id", table_name="transactions")
    op.drop_column("transactions", "decision_snapshot")
    op.drop_column("transactions", "scoring_mode")
    op.drop_column("transactions", "ml_model_version")
    op.drop_column("transactions", "event_time")
    op.drop_column("transactions", "visibility")
    op.drop_column("transactions", "workspace_id")

    op.drop_index("ix_users_workspace_id", table_name="users")
    op.drop_column("users", "workspace_id")
