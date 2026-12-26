"""Transaction model storing PaySim features, contextual signals, ML & rule outputs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.case import FraudCase


def utcnow() -> datetime:
    return datetime.now(UTC)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    txn_ref: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)

    # Clear provenance, workspace isolation, and visibility
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="simulated", index=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False, default="default", index=True)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False, default="private", index=True)
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    batch_job_id: Mapped[int | None] = mapped_column(
        ForeignKey("batch_jobs.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # PaySim canonical fields
    step: Mapped[int] = mapped_column(Integer, nullable=False, default=1, index=True)
    tx_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # PAYMENT|TRANSFER|CASH_OUT|DEBIT|CASH_IN
    amount: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    name_orig: Mapped[str] = mapped_column(String(64), nullable=False)
    old_balance_org: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    new_balance_org: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    name_dest: Mapped[str] = mapped_column(String(64), nullable=False)
    old_balance_dest: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    new_balance_dest: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")

    # Optional contextual RiskLens signals (from simulator / manual / enriched CSV)
    usual_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    usual_location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    device_type: Mapped[str | None] = mapped_column(String(64), nullable=True)  # recognized | unknown
    txns_last_10m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    merchant_familiarity: Mapped[str | None] = mapped_column(String(32), nullable=True)  # regular | unfamiliar
    merchant_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    device_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_quality: Mapped[str | None] = mapped_column(String(24), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)

    # Ground-truth label ONLY for synthetic/labeled benchmark inspection (nullable)
    actual_label: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Risk Scoring outputs & immutable decision snapshot
    ml_model_key: Mapped[str] = mapped_column(String(64), nullable=False, default="rule_only")
    ml_model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scoring_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="post_payment")
    ml_probability: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ml_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rule_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    combined_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, index=True)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="low", index=True)  # low|medium|high
    is_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    ml_weight_used: Mapped[float] = mapped_column(Float, nullable=False, default=0.65)
    threshold_used: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)

    triggered_rules: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    shap_explanation: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    shap_base_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    shadow_model_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    shadow_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    shadow_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    decision_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    fraud_case: Mapped[FraudCase | None] = relationship(back_populates="transaction", uselist=False)
