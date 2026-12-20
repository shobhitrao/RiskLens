"""Admin-only audit log query endpoints."""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.models.audit import AuditLog
from app.models.user import User
from app.schemas.platform import AuditLogResponse, PaginatedAuditLogsResponse

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=PaginatedAuditLogsResponse, summary="Search and paginate immutable audit logs (Admin only)")
def list_audit_logs(
    search: str | None = Query(default=None),
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> PaginatedAuditLogsResponse:
    stmt = select(AuditLog)
    count_stmt = select(func.count(AuditLog.id))

    if search:
        term = f"%{search.strip()}%"
        cond = or_(
            AuditLog.actor_email.ilike(term),
            AuditLog.action.ilike(term),
            AuditLog.resource_id.ilike(term),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if action and action != "all":
        stmt = stmt.where(AuditLog.action == action)
        count_stmt = count_stmt.where(AuditLog.action == action)
    if resource_type and resource_type != "all":
        stmt = stmt.where(AuditLog.resource_type == resource_type)
        count_stmt = count_stmt.where(AuditLog.resource_type == resource_type)

    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(desc(AuditLog.created_at), desc(AuditLog.id)).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PaginatedAuditLogsResponse(
        items=[AuditLogResponse.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )
