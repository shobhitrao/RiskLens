"""Fraud alerts and investigation case management endpoints."""

from __future__ import annotations

import math
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, workspace_scope_filter
from app.models.case import CaseNote, FraudCase
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.transactions import (
    BulkCaseUpdateRequest,
    CaseNoteCreateRequest,
    CaseNoteResponse,
    CaseResponse,
    CaseUpdateRequest,
    PaginatedCasesResponse,
)
from app.services.audit_service import record_audit
from app.services.scoring import _new_ref
from app.services.serializers import serialize_case, serialize_transaction

router = APIRouter(tags=["Alerts & Cases"])


def _load_case(db: Session, case_id: int) -> FraudCase | None:
    return db.scalar(
        select(FraudCase)
        .options(
            joinedload(FraudCase.transaction).joinedload(Transaction.fraud_case),
            joinedload(FraudCase.assigned_to),
            joinedload(FraudCase.notes).joinedload(CaseNote.author),
        )
        .where(FraudCase.id == case_id)
    )


def _list_alerts_query(
    db: Session,
    *,
    current_user: User,
    status_filter: str | None,
    priority_filter: str | None,
    risk_level: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> PaginatedCasesResponse:
    scope_cond = workspace_scope_filter(Transaction, current_user)
    stmt = (
        select(Transaction)
        .outerjoin(FraudCase, FraudCase.transaction_id == Transaction.id)
        .options(
            joinedload(Transaction.fraud_case).joinedload(FraudCase.assigned_to),
            joinedload(Transaction.fraud_case).joinedload(FraudCase.notes).joinedload(CaseNote.author),
        )
        .where(scope_cond, Transaction.is_flagged.is_(True))
    )
    count_stmt = (
        select(func.count(Transaction.id))
        .outerjoin(FraudCase, FraudCase.transaction_id == Transaction.id)
        .where(scope_cond, Transaction.is_flagged.is_(True))
    )

    filters = []
    if status_filter and status_filter != "all":
        sf = status_filter.lower()
        if sf == "open":
            filters.append(or_(FraudCase.status == "open", FraudCase.id.is_(None)))
        else:
            filters.append(FraudCase.status == sf)
    if priority_filter and priority_filter != "all":
        filters.append(FraudCase.priority == priority_filter.lower())
    if risk_level and risk_level != "all":
        filters.append(Transaction.risk_level == risk_level.lower())
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                FraudCase.case_ref.ilike(term),
                Transaction.txn_ref.ilike(term),
                Transaction.location.ilike(term),
                Transaction.merchant_name.ilike(term),
            )
        )

    for f in filters:
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = int(db.scalar(count_stmt) or 0)
    rows = (
        db.scalars(
            stmt.order_by(desc(Transaction.created_at), desc(Transaction.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )

    items = []
    for txn in rows:
        if txn.fraud_case is not None:
            items.append(CaseResponse.model_validate(serialize_case(txn.fraud_case)))
        else:
            prio = "critical" if txn.combined_score >= 85 else ("high" if txn.risk_level == "high" else "medium")
            ts = txn.created_at.isoformat() if txn.created_at else datetime.now(UTC).isoformat()
            items.append(
                CaseResponse.model_validate(
                    {
                        "id": 0,
                        "case_ref": f"ALERT-{txn.txn_ref}",
                        "transaction_id": txn.id,
                        "status": "open",
                        "priority": prio,
                        "assigned_to_id": None,
                        "assigned_to_name": None,
                        "resolution_summary": None,
                        "resolved_at": None,
                        "created_at": ts,
                        "updated_at": ts,
                        "transaction": serialize_transaction(txn),
                        "notes": [],
                    }
                )
            )

    return PaginatedCasesResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


def _list_cases_query(
    db: Session,
    *,
    current_user: User,
    status_filter: str | None,
    priority_filter: str | None,
    risk_level: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> PaginatedCasesResponse:
    scope_cond = workspace_scope_filter(Transaction, current_user)
    stmt = (
        select(FraudCase)
        .join(FraudCase.transaction)
        .options(
            joinedload(FraudCase.transaction).joinedload(Transaction.fraud_case),
            joinedload(FraudCase.assigned_to),
            joinedload(FraudCase.notes).joinedload(CaseNote.author),
        )
        .where(scope_cond)
    )
    count_stmt = select(func.count(FraudCase.id)).join(FraudCase.transaction).where(scope_cond)

    filters = []
    if status_filter and status_filter != "all":
        filters.append(FraudCase.status == status_filter.lower())
    if priority_filter and priority_filter != "all":
        filters.append(FraudCase.priority == priority_filter.lower())
    if risk_level and risk_level != "all":
        filters.append(Transaction.risk_level == risk_level.lower())
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                FraudCase.case_ref.ilike(term),
                Transaction.txn_ref.ilike(term),
                Transaction.location.ilike(term),
                Transaction.merchant_name.ilike(term),
            )
        )

    for f in filters:
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = int(db.scalar(count_stmt) or 0)
    rows = (
        db.scalars(
            stmt.order_by(desc(FraudCase.created_at), desc(FraudCase.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return PaginatedCasesResponse(
        items=[CaseResponse.model_validate(serialize_case(c)) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/alerts", response_model=PaginatedCasesResponse, summary="List fraud alert queue (flagged transactions, with or without an opened case)")
def list_alerts(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedCasesResponse:
    return _list_alerts_query(
        db,
        current_user=current_user,
        status_filter=status,
        priority_filter=priority,
        risk_level=risk_level,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("/alerts/{txn_id}/open-case", response_model=CaseResponse, status_code=status.HTTP_201_CREATED, summary="Manually open an investigation case for a flagged transaction (idempotent)")
def open_case_for_alert(
    txn_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseResponse:
    txn = db.scalar(
        select(Transaction)
        .options(joinedload(Transaction.fraud_case))
        .where(Transaction.id == txn_id, workspace_scope_filter(Transaction, current_user))
    )
    if txn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")

    if current_user.role == "demo":
        prio = "critical" if txn.combined_score >= 85 else ("high" if txn.risk_level == "high" else "medium")
        ts = datetime.now(UTC).isoformat()
        return CaseResponse.model_validate(
            {
                "id": 0,
                "case_ref": f"DEMO-CASE-{txn.txn_ref}",
                "transaction_id": txn.id,
                "status": "open",
                "priority": prio,
                "assigned_to_id": None,
                "assigned_to_name": None,
                "resolution_summary": None,
                "resolved_at": None,
                "created_at": ts,
                "updated_at": ts,
                "transaction": serialize_transaction(txn),
                "notes": [],
            }
        )

    existing = db.scalar(select(FraudCase).where(FraudCase.transaction_id == txn.id))
    if existing is not None:
        loaded = _load_case(db, existing.id)
        return CaseResponse.model_validate(serialize_case(loaded))  # type: ignore[arg-type]

    prio = "critical" if txn.combined_score >= 85 else ("high" if txn.risk_level == "high" else "medium")
    fraud_case = FraudCase(
        case_ref=_new_ref("CASE"),
        transaction_id=txn.id,
        status="open",
        priority=prio,
    )
    db.add(fraud_case)
    db.flush()
    record_audit(
        db,
        action="case.opened_manual",
        resource_type="fraud_case",
        resource_id=fraud_case.case_ref,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"transaction_id": txn.id, "txn_ref": txn.txn_ref},
        commit=False,
    )
    db.commit()
    loaded = _load_case(db, fraud_case.id)
    return CaseResponse.model_validate(serialize_case(loaded))  # type: ignore[arg-type]


@router.get("/cases", response_model=PaginatedCasesResponse, summary="List fraud investigation cases")
def list_cases(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedCasesResponse:
    return _list_cases_query(
        db,
        current_user=current_user,
        status_filter=status,
        priority_filter=priority,
        risk_level=risk_level,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/cases/assignees", summary="List active analysts and admins available for case assignment")
def list_case_assignees(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    if current_user.role == "demo":
        return [
            {
                "id": 0,
                "full_name": current_user.full_name,
                "email": current_user.email,
                "role": "demo",
            }
        ]
    users = db.scalars(
        select(User)
        .where(User.is_active.is_(True), User.workspace_id == current_user.workspace_id)
        .order_by(User.full_name)
    ).all()
    return [{"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role} for u in users]


@router.get("/cases/{case_id}", response_model=CaseResponse, summary="Get investigation case detail with notes and SHAP")
def get_case(
    case_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseResponse:
    fraud_case = _load_case(db, case_id)
    if fraud_case is None or (
        current_user.role != "demo" and fraud_case.transaction.workspace_id != current_user.workspace_id
    ) or (
        current_user.role == "demo" and fraud_case.transaction.visibility != "public_preview"
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return CaseResponse.model_validate(serialize_case(fraud_case))


@router.patch("/cases/{case_id}", response_model=CaseResponse, summary="Update case status, priority, assignee, or resolution")
def update_case(
    case_id: int,
    payload: CaseUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseResponse:
    if current_user.role == "demo":
        loaded = _load_case(db, case_id)
        if loaded is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        serialized = serialize_case(loaded)
        if payload.status is not None:
            serialized["status"] = payload.status
            serialized["resolved_at"] = (
                datetime.now(UTC).isoformat()
                if payload.status in ("confirmed_fraud", "false_alarm")
                else None
            )
        if payload.priority is not None:
            serialized["priority"] = payload.priority
        if payload.assigned_to_id is not None:
            serialized["assigned_to_id"] = 0
            serialized["assigned_to_name"] = current_user.full_name
        if payload.resolution_summary is not None:
            serialized["resolution_summary"] = payload.resolution_summary
        serialized["updated_at"] = datetime.now(UTC).isoformat()
        return CaseResponse.model_validate(serialized)

    fraud_case = db.get(FraudCase, case_id)
    if fraud_case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    changes: dict = {}
    if payload.status is not None and payload.status != fraud_case.status:
        changes["status"] = {"from": fraud_case.status, "to": payload.status}
        fraud_case.status = payload.status
        if payload.status in ("confirmed_fraud", "false_alarm"):
            fraud_case.resolved_at = datetime.now(UTC)
        else:
            fraud_case.resolved_at = None

    if payload.priority is not None and payload.priority != fraud_case.priority:
        changes["priority"] = {"from": fraud_case.priority, "to": payload.priority}
        fraud_case.priority = payload.priority

    if payload.assigned_to_id is not None:
        assignee = db.get(User, payload.assigned_to_id)
        if assignee is None or not assignee.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Assignee user not found or inactive")
        changes["assigned_to_id"] = {"from": fraud_case.assigned_to_id, "to": assignee.id}
        fraud_case.assigned_to_id = assignee.id

    if payload.resolution_summary is not None:
        fraud_case.resolution_summary = payload.resolution_summary
        changes["resolution_summary_updated"] = True

    record_audit(
        db,
        action="case.updated",
        resource_type="fraud_case",
        resource_id=fraud_case.case_ref,
        actor=current_user,
        ip_address=get_client_ip(request),
        details=changes,
        commit=False,
    )
    db.commit()

    refreshed = _load_case(db, case_id)
    return CaseResponse.model_validate(serialize_case(refreshed))  # type: ignore[arg-type]


@router.post("/cases/{case_id}/notes", response_model=CaseNoteResponse, status_code=status.HTTP_201_CREATED, summary="Add an investigation note to a case")
def add_case_note(
    case_id: int,
    payload: CaseNoteCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseNoteResponse:
    fraud_case = db.get(FraudCase, case_id)
    if fraud_case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    if current_user.role == "demo":
        return CaseNoteResponse(
            id=0,
            case_id=case_id,
            author_id=0,
            author_name=current_user.full_name,
            author_role="demo",
            body=payload.body.strip(),
            created_at=datetime.now(UTC),
        )

    note = CaseNote(case_id=case_id, author_id=current_user.id, body=payload.body.strip())
    db.add(note)
    record_audit(
        db,
        action="case.note_added",
        resource_type="fraud_case",
        resource_id=fraud_case.case_ref,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"note_length": len(note.body)},
        commit=False,
    )
    db.commit()
    db.refresh(note)

    return CaseNoteResponse(
        id=note.id,
        case_id=note.case_id,
        author_id=current_user.id,
        author_name=current_user.full_name,
        author_role=current_user.role,
        body=note.body,
        created_at=note.created_at,
    )


@router.post("/cases/bulk-update", summary="Bulk update disposition status across selected fraud cases")
def bulk_update_cases(
    payload: BulkCaseUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    unique_ids = list(dict.fromkeys(payload.case_ids))
    cases = db.scalars(select(FraudCase).where(FraudCase.id.in_(unique_ids))).all()
    if not cases:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No matching cases found")

    if current_user.role == "demo":
        return {"updated_count": len(cases), "status": payload.status}

    now = datetime.now(UTC)
    for c in cases:
        c.status = payload.status
        c.resolved_at = now if payload.status in ("confirmed_fraud", "false_alarm") else None
        if payload.resolution_summary is not None:
            c.resolution_summary = payload.resolution_summary

    record_audit(
        db,
        action="case.bulk_updated",
        resource_type="fraud_case",
        resource_id=f"{len(cases)}_cases",
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"case_ids": [c.id for c in cases], "status": payload.status},
        commit=False,
    )
    db.commit()
    return {"updated_count": len(cases), "status": payload.status}
