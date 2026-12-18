"""Initial RiskLens schema covering users, auth tokens, transactions, cases, rules, ML models, batch jobs, settings, and audit logs.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-17 09:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="analyst"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_jti", "refresh_tokens", ["jti"], unique=True)
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"])

    op.create_table(
        "batch_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_ref", sa.String(length=64), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="completed"),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("flagged_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("high_risk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("medium_risk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("low_risk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_batch_jobs_id", "batch_jobs", ["id"])
    op.create_index("ix_batch_jobs_job_ref", "batch_jobs", ["job_ref"], unique=True)
    op.create_index("ix_batch_jobs_created_at", "batch_jobs", ["created_at"])

    op.create_table(
        "fraud_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="behavioral"),
        sa.Column("points", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fraud_rules_code", "fraud_rules", ["code"], unique=True)

    op.create_table(
        "ml_models",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("model_key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("family", sa.String(length=32), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("artifact_path", sa.String(length=255), nullable=False),
        sa.Column("dataset_source", sa.String(length=64), nullable=False),
        sa.Column("dataset_label", sa.String(length=255), nullable=False),
        sa.Column("class_weight_strategy", sa.String(length=64), nullable=False),
        sa.Column("optimal_threshold", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("precision", sa.Float(), nullable=False, server_default="0"),
        sa.Column("recall", sa.Float(), nullable=False, server_default="0"),
        sa.Column("f1_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("pr_auc", sa.Float(), nullable=False, server_default="0"),
        sa.Column("roc_auc", sa.Float(), nullable=False, server_default="0"),
        sa.Column("is_champion", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("trained_at", sa.String(length=64), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ml_models_model_key", "ml_models", ["model_key"], unique=True)
    op.create_index("ix_ml_models_is_active", "ml_models", ["is_active"])

    op.create_table(
        "risk_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("medium_risk_threshold", sa.Float(), nullable=False, server_default="35"),
        sa.Column("high_risk_threshold", sa.Float(), nullable=False, server_default="70"),
        sa.Column("ml_weight", sa.Float(), nullable=False, server_default="0.65"),
        sa.Column("ml_threshold_override", sa.Float(), nullable=True),
        sa.Column("auto_create_case_for_high", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("auto_flag_on_ml_threshold", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("live_interval_seconds", sa.Float(), nullable=False, server_default="2.0"),
        sa.Column("live_fraud_rate", sa.Float(), nullable=False, server_default="0.14"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("txn_ref", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="simulated"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("batch_job_id", sa.Integer(), sa.ForeignKey("batch_jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("tx_type", sa.String(length=32), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("name_orig", sa.String(length=64), nullable=False),
        sa.Column("old_balance_org", sa.Float(), nullable=False, server_default="0"),
        sa.Column("new_balance_org", sa.Float(), nullable=False, server_default="0"),
        sa.Column("name_dest", sa.String(length=64), nullable=False),
        sa.Column("old_balance_dest", sa.Float(), nullable=False, server_default="0"),
        sa.Column("new_balance_dest", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("usual_amount", sa.Float(), nullable=True),
        sa.Column("location", sa.String(length=120), nullable=True),
        sa.Column("usual_location", sa.String(length=120), nullable=True),
        sa.Column("device_type", sa.String(length=64), nullable=True),
        sa.Column("txns_last_10m", sa.Integer(), nullable=True),
        sa.Column("merchant_familiarity", sa.String(length=32), nullable=True),
        sa.Column("merchant_name", sa.String(length=120), nullable=True),
        sa.Column("actual_label", sa.Integer(), nullable=True),
        sa.Column("ml_model_key", sa.String(length=64), nullable=False, server_default="rule_only"),
        sa.Column("ml_probability", sa.Float(), nullable=False, server_default="0"),
        sa.Column("ml_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("rule_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("combined_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("risk_level", sa.String(length=16), nullable=False, server_default="low"),
        sa.Column("is_flagged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ml_weight_used", sa.Float(), nullable=False, server_default="0.65"),
        sa.Column("threshold_used", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("triggered_rules", sa.JSON(), nullable=False),
        sa.Column("shap_explanation", sa.JSON(), nullable=False),
        sa.Column("shap_base_value", sa.Float(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_transactions_id", "transactions", ["id"])
    op.create_index("ix_transactions_txn_ref", "transactions", ["txn_ref"], unique=True)
    op.create_index("ix_transactions_source", "transactions", ["source"])
    op.create_index("ix_transactions_is_simulated", "transactions", ["is_simulated"])
    op.create_index("ix_transactions_batch_job_id", "transactions", ["batch_job_id"])
    op.create_index("ix_transactions_step", "transactions", ["step"])
    op.create_index("ix_transactions_tx_type", "transactions", ["tx_type"])
    op.create_index("ix_transactions_amount", "transactions", ["amount"])
    op.create_index("ix_transactions_combined_score", "transactions", ["combined_score"])
    op.create_index("ix_transactions_risk_level", "transactions", ["risk_level"])
    op.create_index("ix_transactions_is_flagged", "transactions", ["is_flagged"])
    op.create_index("ix_transactions_created_at", "transactions", ["created_at"])

    op.create_table(
        "fraud_cases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("case_ref", sa.String(length=64), nullable=False),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="high"),
        sa.Column("assigned_to_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolution_summary", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fraud_cases_id", "fraud_cases", ["id"])
    op.create_index("ix_fraud_cases_case_ref", "fraud_cases", ["case_ref"], unique=True)
    op.create_index("ix_fraud_cases_transaction_id", "fraud_cases", ["transaction_id"], unique=True)
    op.create_index("ix_fraud_cases_status", "fraud_cases", ["status"])
    op.create_index("ix_fraud_cases_priority", "fraud_cases", ["priority"])
    op.create_index("ix_fraud_cases_assigned_to_id", "fraud_cases", ["assigned_to_id"])
    op.create_index("ix_fraud_cases_created_at", "fraud_cases", ["created_at"])

    op.create_table(
        "case_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_case_notes_case_id", "case_notes", ["case_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_email", sa.String(length=255), nullable=False, server_default="system"),
        sa.Column("actor_role", sa.String(length=32), nullable=False, server_default="system"),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=120), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_id", "audit_logs", ["id"])
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_resource_type", "audit_logs", ["resource_type"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("case_notes")
    op.drop_table("fraud_cases")
    op.drop_table("transactions")
    op.drop_table("risk_settings")
    op.drop_table("ml_models")
    op.drop_table("fraud_rules")
    op.drop_table("batch_jobs")
    op.drop_table("refresh_tokens")
    op.drop_table("users")
