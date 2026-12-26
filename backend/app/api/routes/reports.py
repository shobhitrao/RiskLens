"""Reporting summaries and CSV/JSON export endpoints."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, require_roles, workspace_scope_filter
from app.core.security import sanitize_csv_cell
from app.models.audit import AuditLog
from app.models.case import FraudCase
from app.models.transaction import Transaction
from app.models.user import User
from app.services.audit_service import record_audit

router = APIRouter(prefix="/reports", tags=["Reports & Export"])


def _parse_iso(val: str | None) -> datetime | None:
    if not val or not val.strip():
        return None
    raw = val.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt
    except ValueError:
        return None


@router.get("/summary", summary="Executive risk summary for reports view")
def report_summary(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    source: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    filters = [workspace_scope_filter(Transaction, current_user)]
    dt_from = _parse_iso(date_from)
    dt_to = _parse_iso(date_to)
    if dt_from is not None:
        filters.append(Transaction.created_at >= dt_from)
    if dt_to is not None:
        filters.append(Transaction.created_at <= dt_to)
    if source and source != "all":
        filters.append(Transaction.source == source.lower())

    total = int(db.scalar(select(func.count(Transaction.id)).where(*filters)) or 0)
    flagged = int(db.scalar(select(func.count(Transaction.id)).where(*filters, Transaction.is_flagged.is_(True))) or 0)
    total_volume = round(float(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0.0)).where(*filters)) or 0.0), 2)
    flagged_volume = round(
        float(
            db.scalar(
                select(func.coalesce(func.sum(Transaction.amount), 0.0)).where(*filters, Transaction.is_flagged.is_(True))
            )
            or 0.0
        ),
        2,
    )

    source_rows = db.execute(select(Transaction.source, func.count(Transaction.id)).where(*filters).group_by(Transaction.source)).all()
    risk_rows = db.execute(
        select(Transaction.risk_level, func.count(Transaction.id), func.coalesce(func.sum(Transaction.amount), 0.0))
        .where(*filters)
        .group_by(Transaction.risk_level)
    ).all()
    type_rows = db.execute(
        select(Transaction.tx_type, func.count(Transaction.id))
        .where(*filters)
        .group_by(Transaction.tx_type)
        .order_by(desc(func.count(Transaction.id)))
    ).all()
    case_rows = db.execute(
        select(FraudCase.status, func.count(FraudCase.id))
        .join(FraudCase.transaction)
        .where(*filters)
        .group_by(FraudCase.status)
    ).all()

    risk_map = {lvl: (int(cnt), round(float(vol or 0.0), 2)) for lvl, cnt, vol in risk_rows}

    return {
        "total_transactions": total,
        "flagged_transactions": flagged,
        "flagged_rate": round((flagged / total * 100.0) if total else 0.0, 2),
        "total_volume": total_volume,
        "flagged_volume": flagged_volume,
        "by_source": [{"source": src, "count": int(cnt)} for src, cnt in source_rows],
        "by_risk": [
            {"risk_level": k, "count": risk_map.get(k, (0, 0.0))[0], "volume": risk_map.get(k, (0, 0.0))[1]}
            for k in ("low", "medium", "high")
        ],
        "by_type": [{"type": tx_type, "count": int(cnt)} for tx_type, cnt in type_rows],
        "case_status": [{"status": st, "count": int(cnt)} for st, cnt in case_rows],
    }


@router.get("/export/transactions.csv", summary="Export filtered transactions as CSV")
def export_transactions_csv(
    request: Request,
    risk_level: str | None = None,
    source: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    stmt = (
        select(Transaction)
        .where(workspace_scope_filter(Transaction, current_user))
        .order_by(desc(Transaction.created_at))
    )
    dt_from = _parse_iso(date_from)
    dt_to = _parse_iso(date_to)
    if dt_from is not None:
        stmt = stmt.where(Transaction.created_at >= dt_from)
    if dt_to is not None:
        stmt = stmt.where(Transaction.created_at <= dt_to)
    if risk_level and risk_level != "all":
        stmt = stmt.where(Transaction.risk_level == risk_level.lower())
    if source and source != "all":
        stmt = stmt.where(Transaction.source == source.lower())

    rows = db.scalars(stmt.limit(5000)).all()
    record_audit(
        db,
        action="report.export_transactions",
        resource_type="report",
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"rows": len(rows), "risk_level": risk_level, "source": source},
        commit=True,
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "txn_ref",
            "created_at",
            "source",
            "is_simulated",
            "type",
            "amount",
            "currency",
            "location",
            "device_type",
            "ml_model_key",
            "ml_probability",
            "rule_score",
            "combined_score",
            "risk_level",
            "is_flagged",
            "triggered_rules",
        ]
    )
    for t in rows:
        writer.writerow(
            [
                sanitize_csv_cell(t.txn_ref),
                t.created_at.isoformat() if t.created_at else "",
                sanitize_csv_cell(t.source),
                t.is_simulated,
                sanitize_csv_cell(t.tx_type),
                t.amount,
                sanitize_csv_cell(t.currency),
                sanitize_csv_cell(t.location or ""),
                sanitize_csv_cell(t.device_type or ""),
                sanitize_csv_cell(t.ml_model_key),
                t.ml_probability,
                t.rule_score,
                t.combined_score,
                sanitize_csv_cell(t.risk_level),
                t.is_flagged,
                sanitize_csv_cell("; ".join(r.get("name", "") for r in (t.triggered_rules or []))),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=risklens_transactions.csv"},
    )


@router.get("/export/cases.csv", summary="Export fraud cases as CSV")
def export_cases_csv(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    rows = (
        db.scalars(
            select(FraudCase)
            .join(FraudCase.transaction)
            .options(joinedload(FraudCase.transaction), joinedload(FraudCase.assigned_to))
            .where(workspace_scope_filter(Transaction, current_user))
            .order_by(desc(FraudCase.created_at))
            .limit(5000)
        )
        .unique()
        .all()
    )
    record_audit(
        db,
        action="report.export_cases",
        resource_type="report",
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"rows": len(rows)},
        commit=True,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "case_ref",
            "txn_ref",
            "status",
            "priority",
            "assigned_to",
            "amount",
            "combined_score",
            "risk_level",
            "is_simulated",
            "resolution_summary",
            "created_at",
            "resolved_at",
        ]
    )
    for c in rows:
        writer.writerow(
            [
                sanitize_csv_cell(c.case_ref),
                sanitize_csv_cell(c.transaction.txn_ref),
                sanitize_csv_cell(c.status),
                sanitize_csv_cell(c.priority),
                sanitize_csv_cell(c.assigned_to.full_name if c.assigned_to else ""),
                c.transaction.amount,
                c.transaction.combined_score,
                sanitize_csv_cell(c.transaction.risk_level),
                c.transaction.is_simulated,
                sanitize_csv_cell(c.resolution_summary or ""),
                c.created_at.isoformat() if c.created_at else "",
                c.resolved_at.isoformat() if c.resolved_at else "",
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=risklens_cases.csv"},
    )


@router.get("/export/audit.csv", summary="Export audit logs as CSV (Admin only)")
def export_audit_csv(
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    rows = db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(5000)).all()
    record_audit(
        db,
        action="report.export_audit",
        resource_type="report",
        actor=admin,
        ip_address=get_client_ip(request),
        details={"rows": len(rows)},
        commit=True,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "created_at", "actor_email", "actor_role", "action", "resource_type", "resource_id", "ip_address", "details"])
    for a in rows:
        writer.writerow(
            [
                a.id,
                a.created_at.isoformat() if a.created_at else "",
                sanitize_csv_cell(a.actor_email),
                sanitize_csv_cell(a.actor_role),
                sanitize_csv_cell(a.action),
                sanitize_csv_cell(a.resource_type),
                sanitize_csv_cell(a.resource_id or ""),
                sanitize_csv_cell(a.ip_address or ""),
                sanitize_csv_cell(str(a.details)),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=risklens_audit_logs.csv"},
    )
