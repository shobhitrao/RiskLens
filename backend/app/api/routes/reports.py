"""Reporting summaries and CSV/JSON export endpoints."""

from __future__ import annotations

import csv
import io
from collections import Counter

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, require_roles
from app.models.audit import AuditLog
from app.models.case import FraudCase
from app.models.transaction import Transaction
from app.models.user import User
from app.services.audit_service import record_audit

router = APIRouter(prefix="/reports", tags=["Reports & Export"])


@router.get("/summary", summary="Executive risk summary for reports view")
def report_summary(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    txns = db.scalars(select(Transaction).order_by(desc(Transaction.created_at)).limit(2000)).all()
    cases = db.scalars(select(FraudCase)).all()

    by_source: Counter[str] = Counter()
    by_risk: Counter[str] = Counter()
    by_type: Counter[str] = Counter()
    volume_by_risk: dict[str, float] = {"low": 0.0, "medium": 0.0, "high": 0.0}
    for t in txns:
        by_source[t.source] += 1
        by_risk[t.risk_level] += 1
        by_type[t.tx_type] += 1
        volume_by_risk[t.risk_level] = round(volume_by_risk.get(t.risk_level, 0.0) + t.amount, 2)

    case_status: Counter[str] = Counter(c.status for c in cases)
    total = len(txns)
    flagged = sum(1 for t in txns if t.is_flagged)
    total_volume = round(sum(t.amount for t in txns), 2)
    flagged_volume = round(sum(t.amount for t in txns if t.is_flagged), 2)

    return {
        "total_transactions": total,
        "flagged_transactions": flagged,
        "flagged_rate": round((flagged / total * 100.0) if total else 0.0, 2),
        "total_volume": total_volume,
        "flagged_volume": flagged_volume,
        "by_source": [{"source": k, "count": v} for k, v in by_source.items()],
        "by_risk": [{"risk_level": k, "count": by_risk[k], "volume": volume_by_risk.get(k, 0.0)} for k in ("low", "medium", "high")],
        "by_type": [{"type": k, "count": v} for k, v in by_type.most_common()],
        "case_status": [{"status": k, "count": v} for k, v in case_status.items()],
    }


@router.get("/export/transactions.csv", summary="Export filtered transactions as CSV")
def export_transactions_csv(
    request: Request,
    risk_level: str | None = None,
    source: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    stmt = select(Transaction).order_by(desc(Transaction.created_at))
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
                t.txn_ref,
                t.created_at.isoformat() if t.created_at else "",
                t.source,
                t.is_simulated,
                t.tx_type,
                t.amount,
                t.currency,
                t.location or "",
                t.device_type or "",
                t.ml_model_key,
                t.ml_probability,
                t.rule_score,
                t.combined_score,
                t.risk_level,
                t.is_flagged,
                "; ".join(r.get("name", "") for r in (t.triggered_rules or [])),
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
            .options(joinedload(FraudCase.transaction), joinedload(FraudCase.assigned_to))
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
                c.case_ref,
                c.transaction.txn_ref,
                c.status,
                c.priority,
                c.assigned_to.full_name if c.assigned_to else "",
                c.transaction.amount,
                c.transaction.combined_score,
                c.transaction.risk_level,
                c.transaction.is_simulated,
                c.resolution_summary or "",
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
        writer.writerow([a.id, a.created_at.isoformat() if a.created_at else "", a.actor_email, a.actor_role, a.action, a.resource_type, a.resource_id or "", a.ip_address or "", str(a.details)])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=risklens_audit_logs.csv"},
    )
