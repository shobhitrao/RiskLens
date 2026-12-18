"""Persisted ML model registry metadata model."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class MLModelRecord(Base):
    __tablename__ = "ml_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    family: Mapped[str] = mapped_column(String(32), nullable=False)  # linear | tree
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(255), nullable=False)
    dataset_source: Mapped[str] = mapped_column(String(64), nullable=False)  # paysim_csv | synthetic_paysim_schema
    dataset_label: Mapped[str] = mapped_column(String(255), nullable=False)
    class_weight_strategy: Mapped[str] = mapped_column(String(64), nullable=False)

    optimal_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    precision: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    f1_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pr_auc: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    roc_auc: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    is_champion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    trained_at: Mapped[str] = mapped_column(String(64), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
