"""Singleton platform risk scoring settings."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class RiskSettings(Base):
    __tablename__ = "risk_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    medium_risk_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=35.0)
    high_risk_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=70.0)
    ml_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.65)
    ml_threshold_override: Mapped[float | None] = mapped_column(Float, nullable=True)
    auto_create_case_for_high: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_flag_on_ml_threshold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    live_interval_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=2.0)
    live_fraud_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.14)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
