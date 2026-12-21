"""Fraud alerts and investigation case management endpoints."""

from __future__ import annotations

import math
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user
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
from app.services.serializers import serialize_case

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


def _list_cases_query(
    db: Session,
    *,
    status_filter: str | None,
    priority_filter: str | None,
    risk_level: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> PaginatedCasesResponse:
    stmt = (
        select(FraudCase)
        .join(FraudCase.transaction)
        .options(
            joinedload(FraudCase.transaction).joinedload(Transaction.fraud_case),
            joinedload(FraudCase.assigned_to),
            joinedload(FraudCase.notes).joinedload(CaseNote.author),
        )
    )
    count_stmt = select(func.count(FraudCase.id)).join(FraudCase.transaction)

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


@router.get("/alerts", response_model=PaginatedCasesResponse, summary="List fraud alert queue (flagged cases)")
def list_alerts(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedCasesResponse:
    return _list_cases_query(
        db,
        status_filter=status,
        priority_filter=priority,
        risk_level=risk_level,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/cases", response_model=PaginatedCasesResponse, summary="List fraud investigation cases")
def list_cases(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedCasesResponse:
    return _list_cases_query(
        db,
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
    users = db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)).all()
    return [{"id": u.id, "full_name": u.full_name, "email": u.email, "role": u.role} for u in users]


@router.get("/cases/{case_id}", response_model=CaseResponse, summary="Get investigation case detail with notes and SHAP")
def get_case(
    case_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseResponse:
    fraud_case = _load_case(db, case_id)
    if fraud_case is None:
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
