"""Watchlist ORM model for entity blocklist and trusted allowlist rules."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class WatchlistEntry(Base):
    __tablename__ = "watchlist_entries"
    __table_args__ = (
        UniqueConstraint("workspace_id", "entity_type", "match_value", name="uq_watchlist_ws_entity_match"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[str] = mapped_column(String(64), nullable=False, default="default", index=True)
    # account | merchant | location
    entity_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    match_value: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    display_value: Mapped[str] = mapped_column(String(160), nullable=False)
    # block | trust
    list_type: Mapped[str] = mapped_column(String(16), nullable=False, default="block", index=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
