"""FraudCase and CaseNote models for persistent investigation workflow."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.transaction import Transaction
    from app.models.user import User


def utcnow() -> datetime:
    return datetime.now(UTC)


class FraudCase(Base):
    __tablename__ = "fraud_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    case_ref: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    # open | investigating | escalated | confirmed_fraud | false_alarm
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open", index=True)
    # low | medium | high | critical
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="high", index=True)
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    resolution_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    transaction: Mapped[Transaction] = relationship(back_populates="fraud_case")
    assigned_to: Mapped[User | None] = relationship(foreign_keys=[assigned_to_id])
    notes: Mapped[list[CaseNote]] = relationship(
        back_populates="fraud_case", cascade="all, delete-orphan", order_by="CaseNote.created_at.asc()"
    )


class CaseNote(Base):
    __tablename__ = "case_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    fraud_case: Mapped[FraudCase] = relationship(back_populates="notes")
    author: Mapped[User | None] = relationship(foreign_keys=[author_id])
