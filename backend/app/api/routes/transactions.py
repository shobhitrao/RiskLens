"""Transaction analysis, search, pagination, and detail endpoints."""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, get_demo_sid, workspace_scope_filter
from app.core.rate_limit import enforce_rate_limit
from app.models.case import FraudCase
from app.models.transaction import Transaction
from app.models.user import User
from app.models.watchlist import WatchlistEntry
from app.schemas.transactions import (
    PaginatedTransactionsResponse,
    TransactionAnalyzeRequest,
    TransactionResponse,
)
from app.services.audit_service import record_audit
from app.services.scoring import score_and_persist_transaction, score_transaction_ephemeral
from app.services.serializers import serialize_transaction
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.get("", response_model=PaginatedTransactionsResponse, summary="Search, filter, and paginate transactions")
def list_transactions(
    search: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    tx_type: str | None = Query(default=None),
    source: str | None = Query(default=None),
    is_flagged: bool | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedTransactionsResponse:
    scope_cond = workspace_scope_filter(Transaction, current_user)
    stmt = select(Transaction).options(joinedload(Transaction.fraud_case)).where(scope_cond)
    count_stmt = select(func.count(Transaction.id)).where(scope_cond)

    filters = []
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Transaction.txn_ref.ilike(term),
                Transaction.location.ilike(term),
                Transaction.merchant_name.ilike(term),
                Transaction.name_orig.ilike(term),
                Transaction.name_dest.ilike(term),
            )
        )
    if risk_level and risk_level != "all":
        filters.append(Transaction.risk_level == risk_level.lower())
    if tx_type and tx_type != "all":
        filters.append(Transaction.tx_type == tx_type.upper())
    if source and source != "all":
        filters.append(Transaction.source == source.lower())
    if is_flagged is not None:
        filters.append(Transaction.is_flagged.is_(is_flagged))

    for f in filters:
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = int(db.scalar(count_stmt) or 0)

    sort_col_map = {
        "created_at": Transaction.created_at,
        "amount": Transaction.amount,
        "combined_score": Transaction.combined_score,
        "ml_probability": Transaction.ml_probability,
        "rule_score": Transaction.rule_score,
    }
    col = sort_col_map.get(sort_by, Transaction.created_at)
    order_expr = asc(col) if sort_dir.lower() == "asc" else desc(col)

    rows = (
        db.scalars(
            stmt.order_by(order_expr, desc(Transaction.id)).offset((page - 1) * page_size).limit(page_size)
        )
        .unique()
        .all()
    )
    total_pages = max(1, math.ceil(total / page_size))

    return PaginatedTransactionsResponse(
        items=[TransactionResponse.model_validate(serialize_transaction(r)) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def _summarize_account(db: Session, column, identifier: str, current_user: User) -> dict:
    clean = identifier.strip()
    scope_cond = workspace_scope_filter(Transaction, current_user)
    txns = (
        db.scalars(
            select(Transaction)
            .options(joinedload(Transaction.fraud_case))
            .where(scope_cond, column == clean)
            .order_by(desc(Transaction.created_at), desc(Transaction.id))
            .limit(50)
        )
        .unique()
        .all()
    )
    total_count = int(db.scalar(select(func.count(Transaction.id)).where(scope_cond, column == clean)) or 0)
    flagged_count = int(
        db.scalar(select(func.count(Transaction.id)).where(scope_cond, column == clean, Transaction.is_flagged.is_(True))) or 0
    )
    total_amount = round(
        float(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0.0)).where(scope_cond, column == clean)) or 0.0), 2
    )
    avg_score = round(
        float(db.scalar(select(func.coalesce(func.avg(Transaction.combined_score), 0.0)).where(scope_cond, column == clean)) or 0.0),
        1,
    )
    confirmed_fraud = int(
        db.scalar(
            select(func.count(FraudCase.id))
            .join(FraudCase.transaction)
            .where(scope_cond, column == clean, FraudCase.status == "confirmed_fraud")
        )
        or 0
    )
    watch = db.scalar(
        select(WatchlistEntry).where(
            WatchlistEntry.workspace_id == current_user.workspace_id,
            WatchlistEntry.entity_type == "account",
            WatchlistEntry.match_value == clean.lower(),
            WatchlistEntry.is_active.is_(True),
        )
    )
    locations = sorted({t.location for t in txns if t.location})[:8]
    devices = sorted({t.device_type for t in txns if t.device_type})[:4]
    return {
        "identifier": clean,
        "count": total_count,
        "flagged_count": flagged_count,
        "confirmed_fraud_count": confirmed_fraud,
        "total_amount": total_amount,
        "avg_score": avg_score,
        "locations": locations,
        "devices": devices,
        "watchlist_status": watch.list_type if watch else None,
        "recent": [
            {
                "id": t.id,
                "txn_ref": t.txn_ref,
                "tx_type": t.tx_type,
                "amount": t.amount,
                "combined_score": t.combined_score,
                "risk_level": t.risk_level,
                "is_flagged": t.is_flagged,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in txns[:5]
        ],
    }


@router.get("/entity-profile", summary="Get entity transaction history and watchlist state for origin/destination accounts")
def get_entity_profile(
    origin: str | None = Query(default=None),
    destination: str | None = Query(default=None),
    merchant: str | None = Query(default=None),
    location: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    merchant_watch = (
        db.scalar(
            select(WatchlistEntry).where(
                WatchlistEntry.workspace_id == current_user.workspace_id,
                WatchlistEntry.entity_type == "merchant",
                WatchlistEntry.match_value == merchant.strip().lower(),
                WatchlistEntry.is_active.is_(True),
            )
        )
        if merchant and merchant.strip()
        else None
    )
    location_watch = (
        db.scalar(
            select(WatchlistEntry).where(
                WatchlistEntry.workspace_id == current_user.workspace_id,
                WatchlistEntry.entity_type == "location",
                WatchlistEntry.match_value == location.strip().lower(),
                WatchlistEntry.is_active.is_(True),
            )
        )
        if location and location.strip()
        else None
    )
    return {
        "origin": _summarize_account(db, Transaction.name_orig, origin, current_user) if origin and origin.strip() else None,
        "destination": _summarize_account(db, Transaction.name_dest, destination, current_user)
        if destination and destination.strip()
        else None,
        "merchant_watchlist_status": merchant_watch.list_type if merchant_watch else None,
        "location_watchlist_status": location_watch.list_type if location_watch else None,
    }


@router.get("/{txn_id}", response_model=TransactionResponse, summary="Get single transaction with full SHAP & rule breakdown")
def get_transaction(
    txn_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionResponse:
    txn = db.scalar(
        select(Transaction)
        .options(joinedload(Transaction.fraud_case))
        .where(Transaction.id == txn_id, workspace_scope_filter(Transaction, current_user))
    )
    if txn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    return TransactionResponse.model_validate(serialize_transaction(txn))


@router.post("/analyze", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED, summary="Manually score a transaction with hybrid ML + rules + SHAP")
async def analyze_transaction(
    payload: TransactionAnalyzeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionResponse:
    data = payload.model_dump()
    if current_user.role == "demo":
        enforce_rate_limit(
            request,
            scope="demo_analyze",
            max_requests=15,
            subject=get_demo_sid(current_user),
        )
        serialized = score_transaction_ephemeral(
            db,
            data,
            source="manual",
            is_simulated=True,
        )
        return TransactionResponse.model_validate(serialized)

    txn = score_and_persist_transaction(
        db,
        data,
        source="manual",
        is_simulated=True,
        workspace_id=current_user.workspace_id,
        visibility="private",
        created_by_id=current_user.id,
        commit=False,
    )
    record_audit(
        db,
        action="transaction.manual_analyze",
        resource_type="transaction",
        resource_id=txn.txn_ref,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={
            "amount": txn.amount,
            "tx_type": txn.tx_type,
            "combined_score": txn.combined_score,
            "risk_level": txn.risk_level,
            "is_flagged": txn.is_flagged,
        },
        commit=False,
    )
    db.commit()
    db.refresh(txn)
    serialized = serialize_transaction(txn)

    await ws_manager.broadcast({"event": "transaction", "payload": serialized})
    if serialized["is_flagged"]:
        await ws_manager.broadcast(
            {
                "event": "fraud_alert",
                "payload": {
                    "transaction": serialized,
                    "case": serialized["fraud_case"],
                    "message": f"Manual check flagged {serialized['txn_ref']} ({serialized['risk_level'].upper()} risk, score {serialized['combined_score']:.1f})",
                },
            }
        )

    return TransactionResponse.model_validate(serialized)
