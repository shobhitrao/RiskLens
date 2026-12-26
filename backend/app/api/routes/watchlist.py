"""Watchlist management endpoints for entity blocklist and trusted allowlist."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, require_roles, workspace_scope_filter
from app.models.user import User
from app.models.watchlist import WatchlistEntry
from app.schemas.platform import (
    WatchlistCreateRequest,
    WatchlistEntryResponse,
    WatchlistUpdateRequest,
)
from app.services.audit_service import record_audit

router = APIRouter(prefix="/watchlist", tags=["Watchlist"])


@router.get("", response_model=list[WatchlistEntryResponse], summary="List blocklist and allowlist entities")
def list_watchlist(
    list_type: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WatchlistEntryResponse]:
    stmt = (
        select(WatchlistEntry)
        .where(workspace_scope_filter(WatchlistEntry, current_user))
        .order_by(desc(WatchlistEntry.created_at), desc(WatchlistEntry.id))
    )
    if list_type and list_type != "all":
        stmt = stmt.where(WatchlistEntry.list_type == list_type.lower())
    if entity_type and entity_type != "all":
        stmt = stmt.where(WatchlistEntry.entity_type == entity_type.lower())
    rows = db.scalars(stmt).all()
    return [WatchlistEntryResponse.model_validate(r) for r in rows]


@router.post("", response_model=WatchlistEntryResponse, status_code=status.HTTP_201_CREATED, summary="Add or update a watchlist entry")
def upsert_watchlist_entry(
    payload: WatchlistCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WatchlistEntryResponse:
    display = payload.value.strip()
    if len(display) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Watchlist value must be at least 2 characters")
    normalized = display.lower()
    reason = payload.reason.strip() if payload.reason and payload.reason.strip() else None

    if current_user.role == "demo":
        return WatchlistEntryResponse(
            id=0,
            entity_type=payload.entity_type,
            match_value=normalized,
            display_value=display,
            list_type=payload.list_type,
            reason=reason,
            is_active=True,
            created_at=datetime.now(UTC),
        )

    existing = db.scalar(
        select(WatchlistEntry).where(
            WatchlistEntry.workspace_id == current_user.workspace_id,
            WatchlistEntry.entity_type == payload.entity_type,
            WatchlistEntry.match_value == normalized,
        )
    )
    if existing is not None:
        existing.display_value = display
        existing.list_type = payload.list_type
        existing.reason = reason or existing.reason
        existing.is_active = True
        entry = existing
        action = "watchlist.updated"
    else:
        entry = WatchlistEntry(
            workspace_id=current_user.workspace_id,
            entity_type=payload.entity_type,
            match_value=normalized,
            display_value=display,
            list_type=payload.list_type,
            reason=reason,
            is_active=True,
            created_by_id=current_user.id,
        )
        db.add(entry)
        db.flush()
        action = "watchlist.added"

    record_audit(
        db,
        action=action,
        resource_type="watchlist",
        resource_id=f"{entry.entity_type}:{entry.display_value}",
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"list_type": entry.list_type, "reason": entry.reason},
        commit=False,
    )
    db.commit()
    db.refresh(entry)
    return WatchlistEntryResponse.model_validate(entry)


@router.patch("/{entry_id}", response_model=WatchlistEntryResponse, summary="Update or toggle watchlist entry (Admin only)")
def update_watchlist_entry(
    entry_id: int,
    payload: WatchlistUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> WatchlistEntryResponse:
    entry = db.scalar(
        select(WatchlistEntry).where(
            WatchlistEntry.id == entry_id,
            WatchlistEntry.workspace_id == admin.workspace_id,
        )
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist entry not found")

    if payload.list_type is not None:
        entry.list_type = payload.list_type
    if payload.is_active is not None:
        entry.is_active = payload.is_active
    if payload.reason is not None:
        entry.reason = payload.reason.strip() or None

    record_audit(
        db,
        action="watchlist.updated",
        resource_type="watchlist",
        resource_id=f"{entry.entity_type}:{entry.display_value}",
        actor=admin,
        ip_address=get_client_ip(request),
        details={"list_type": entry.list_type, "is_active": entry.is_active},
        commit=False,
    )
    db.commit()
    db.refresh(entry)
    return WatchlistEntryResponse.model_validate(entry)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete watchlist entry (Admin only)")
def delete_watchlist_entry(
    entry_id: int,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> None:
    entry = db.scalar(
        select(WatchlistEntry).where(
            WatchlistEntry.id == entry_id,
            WatchlistEntry.workspace_id == admin.workspace_id,
        )
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist entry not found")

    label = f"{entry.entity_type}:{entry.display_value}"
    db.delete(entry)
    record_audit(
        db,
        action="watchlist.deleted",
        resource_type="watchlist",
        resource_id=label,
        actor=admin,
        ip_address=get_client_ip(request),
        commit=True,
    )
