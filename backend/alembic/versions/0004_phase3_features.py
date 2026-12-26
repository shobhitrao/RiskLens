"""Add Phase 3 intelligence columns (geo, device, shadow, idempotency) and F01/F09/F11 tables.

Revision ID: 0004_phase3_features
Revises: 0003_phase1_isolation
Create Date: 2026-12-25 22:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_phase3_features"
down_revision: str | None = "0003_phase1_isolation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("device_id", sa.String(length=64), nullable=True))
    op.add_column("transactions", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("transactions", sa.Column("longitude", sa.Float(), nullable=True))
    op.add_column("transactions", sa.Column("location_quality", sa.String(length=24), nullable=True))
    op.add_column("transactions", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.add_column("transactions", sa.Column("shadow_model_key", sa.String(length=64), nullable=True))
    op.add_column("transactions", sa.Column("shadow_probability", sa.Float(), nullable=True))
    op.add_column("transactions", sa.Column("shadow_latency_ms", sa.Float(), nullable=True))
    op.create_index("ix_transactions_device_id", "transactions", ["device_id"])
    op.create_index("ix_transactions_idempotency_key", "transactions", ["idempotency_key"])
    op.create_index("ix_transactions_name_orig", "transactions", ["name_orig"])
    op.create_index("ix_transactions_name_dest", "transactions", ["name_dest"])

    op.create_table(
        "case_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("primary_case_id", sa.Integer(), sa.ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("linked_case_id", sa.Integer(), sa.ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("link_reason", sa.String(length=240), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("primary_case_id", "linked_case_id", name="uq_case_link_pair"),
    )
    op.create_index("ix_case_links_workspace_id", "case_links", ["workspace_id"])
    op.create_index("ix_case_links_primary_case_id", "case_links", ["primary_case_id"])
    op.create_index("ix_case_links_linked_case_id", "case_links", ["linked_case_id"])

    op.create_table(
        "case_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("confidence", sa.String(length=16), nullable=False, server_default="medium"),
        sa.Column("evidence_ref", sa.String(length=120), nullable=True),
        sa.Column("label_source", sa.String(length=32), nullable=False, server_default="analyst_review"),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_email", sa.String(length=255), nullable=False, server_default="analyst"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_case_feedback_workspace_id", "case_feedback", ["workspace_id"])
    op.create_index("ix_case_feedback_case_id", "case_feedback", ["case_id"])
    op.create_index("ix_case_feedback_transaction_id", "case_feedback", ["transaction_id"])
    op.create_index("ix_case_feedback_created_at", "case_feedback", ["created_at"])

    op.create_table(
        "sandbox_api_keys",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("key_prefix", sa.String(length=24), nullable=False),
        sa.Column("key_hash", sa.String(length=128), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sandbox_api_keys_workspace_id", "sandbox_api_keys", ["workspace_id"])
    op.create_index("ix_sandbox_api_keys_key_hash", "sandbox_api_keys", ["key_hash"], unique=True)

    op.create_table(
        "webhook_endpoints",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("signing_secret", sa.String(length=128), nullable=False),
        sa.Column("events", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_webhook_endpoints_workspace_id", "webhook_endpoints", ["workspace_id"])

    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("endpoint_id", sa.Integer(), sa.ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="delivered"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("response_code", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_webhook_deliveries_endpoint_id", "webhook_deliveries", ["endpoint_id"])
    op.create_index("ix_webhook_deliveries_workspace_id", "webhook_deliveries", ["workspace_id"])
    op.create_index("ix_webhook_deliveries_created_at", "webhook_deliveries", ["created_at"])


def downgrade() -> None:
    op.drop_table("webhook_deliveries")
    op.drop_table("webhook_endpoints")
    op.drop_table("sandbox_api_keys")
    op.drop_table("case_feedback")
    op.drop_table("case_links")

    op.drop_index("ix_transactions_name_dest", table_name="transactions")
    op.drop_index("ix_transactions_name_orig", table_name="transactions")
    op.drop_index("ix_transactions_idempotency_key", table_name="transactions")
    op.drop_index("ix_transactions_device_id", table_name="transactions")
    op.drop_column("transactions", "shadow_latency_ms")
    op.drop_column("transactions", "shadow_probability")
    op.drop_column("transactions", "shadow_model_key")
    op.drop_column("transactions", "idempotency_key")
    op.drop_column("transactions", "location_quality")
    op.drop_column("transactions", "longitude")
    op.drop_column("transactions", "latitude")
    op.drop_column("transactions", "device_id")
