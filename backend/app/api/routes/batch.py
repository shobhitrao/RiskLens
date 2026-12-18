"""CSV batch upload, validation, scoring, job history, and export endpoints."""

from __future__ import annotations

import csv
import io
import uuid
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user
from app.models.batch_job import BatchJob
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.platform import BatchJobResponse
from app.services.audit_service import record_audit
from app.services.ml_service import ml_manager
from app.services.rule_engine import load_enabled_rules
from app.services.scoring import get_active_model, get_risk_settings, score_and_persist_transaction

router = APIRouter(prefix="/batch", tags=["Batch Prediction"])

REQUIRED_COLUMNS = {"type", "amount"}
VALID_TYPES = {"PAYMENT", "TRANSFER", "CASH_OUT", "DEBIT", "CASH_IN"}


def _clean_optional_float(val: Any) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
        return None
    return float(val)


def _clean_optional_int(val: Any) -> int | None:
    if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
        return None
    return int(float(val))


def _clean_optional_str(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    return s if s else None


@router.get("/jobs", response_model=list[BatchJobResponse], summary="List CSV batch scoring jobs")
def list_batch_jobs(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BatchJobResponse]:
    jobs = db.scalars(select(BatchJob).order_by(desc(BatchJob.created_at)).limit(50)).all()
    return [BatchJobResponse.model_validate(j) for j in jobs]


@router.get("/template", summary="Download a sample CSV template compatible with batch upload")
def download_template() -> StreamingResponse:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "step",
            "type",
            "amount",
            "nameOrig",
            "oldbalanceOrg",
            "newbalanceOrig",
            "nameDest",
            "oldbalanceDest",
            "newbalanceDest",
            "usual_amount",
            "location",
            "usual_location",
            "device_type",
            "txns_last_10m",
            "merchant_familiarity",
            "merchant_name",
        ]
    )
    writer.writerow([14, "PAYMENT", 2400, "C100100101", 42000, 39600, "M200200202", 0, 0, 3000, "Delhi", "Delhi", "recognized", 1, "regular", "BigBasket Retail"])
    writer.writerow([2, "TRANSFER", 92000, "C300300303", 92000, 0, "C400400404", 0, 0, 3500, "London", "Delhi", "unknown", 7, "unfamiliar", "Offshore Wire Desk"])
    writer.writerow([22, "CASH_OUT", 18000, "C500500505", 54000, 36000, "C600600606", 12000, 30000, 4000, "Mumbai", "Mumbai", "recognized", 2, "regular", "ATM Terminal"])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=risklens_batch_template.csv"},
    )


@router.post("/upload", response_model=BatchJobResponse, status_code=status.HTTP_201_CREATED, summary="Upload CSV and execute persisted batch fraud prediction")
async def upload_batch_csv(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchJobResponse:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .csv files are accepted")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CSV file is empty")
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="CSV file exceeds 10 MB limit")

    try:
        df = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Failed to parse CSV: {exc}") from exc

    if df.empty:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV contains header but no rows")

    max_rows = get_settings().max_batch_upload_rows
    if len(df) > max_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV has {len(df)} rows; maximum allowed per batch is {max_rows}",
        )

    missing_cols = REQUIRED_COLUMNS - set(df.columns)
    if missing_cols:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV missing required columns: {sorted(missing_cols)}",
        )

    job = BatchJob(
        job_ref=f"BATCH-{uuid.uuid4().hex[:8].upper()}",
        filename=file.filename[:255],
        status="processing",
        total_rows=len(df),
        uploaded_by_id=current_user.id,
    )
    db.add(job)
    db.flush()

    records: list[dict[str, Any]] = []
    for idx, row in df.iterrows():
        tx_type = str(row.get("type", "PAYMENT")).upper().strip()
        if tx_type not in VALID_TYPES:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Row {int(idx) + 1} has unsupported transaction type '{tx_type}'. Allowed: {sorted(VALID_TYPES)}",
            )
        amount = float(row.get("amount", 0.0))
        if amount <= 0 or pd.isna(amount):
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Row {int(idx) + 1} has invalid amount '{row.get('amount')}'",
            )

        rec: dict[str, Any] = {
            "step": _clean_optional_int(row.get("step")) or 14,
            "type": tx_type,
            "amount": amount,
            "nameOrig": _clean_optional_str(row.get("nameOrig")) or f"C{100000000 + int(idx)}",
            "oldbalanceOrg": _clean_optional_float(row.get("oldbalanceOrg")) or 0.0,
            "newbalanceOrig": _clean_optional_float(row.get("newbalanceOrig")),
            "nameDest": _clean_optional_str(row.get("nameDest")) or f"C{200000000 + int(idx)}",
            "oldbalanceDest": _clean_optional_float(row.get("oldbalanceDest")) or 0.0,
            "newbalanceDest": _clean_optional_float(row.get("newbalanceDest")),
            "usual_amount": _clean_optional_float(row.get("usual_amount")),
            "location": _clean_optional_str(row.get("location")),
            "usual_location": _clean_optional_str(row.get("usual_location")),
            "device_type": _clean_optional_str(row.get("device_type")),
            "txns_last_10m": _clean_optional_int(row.get("txns_last_10m")),
            "merchant_familiarity": _clean_optional_str(row.get("merchant_familiarity")),
            "merchant_name": _clean_optional_str(row.get("merchant_name")),
            "actual_label": _clean_optional_int(row.get("isFraud")) if "isFraud" in df.columns else None,
        }
        records.append(rec)

    active_model = get_active_model(db)
    enabled_rules = load_enabled_rules(db)
    risk_settings = get_risk_settings(db)

    ml_outputs = ml_manager.predict_batch(records, active_model, top_k=6)

    flagged = high = med = low = 0
    score_sum = 0.0
    for rec, ml_out in zip(records, ml_outputs):
        txn = score_and_persist_transaction(
            db,
            rec,
            source="batch_csv",
            is_simulated=False,
            created_by_id=current_user.id,
            batch_job_id=job.id,
            actual_label=rec.get("actual_label"),
            commit=False,
            precomputed_ml=ml_out,
            cached_rules=enabled_rules,
            cached_settings=risk_settings,
            cached_model=active_model,
        )
        score_sum += txn.combined_score
        if txn.is_flagged:
            flagged += 1
        if txn.risk_level == "high":
            high += 1
        elif txn.risk_level == "medium":
            med += 1
        else:
            low += 1

    job.status = "completed"
    job.flagged_count = flagged
    job.high_risk_count = high
    job.medium_risk_count = med
    job.low_risk_count = low
    job.avg_score = round(score_sum / max(1, len(records)), 2)

    record_audit(
        db,
        action="batch.uploaded",
        resource_type="batch_job",
        resource_id=job.job_ref,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"filename": job.filename, "rows": job.total_rows, "flagged": job.flagged_count},
        commit=False,
    )
    db.commit()
    db.refresh(job)
    return BatchJobResponse.model_validate(job)


@router.get("/jobs/{job_id}/export", summary="Download scored CSV predictions for a batch job")
def export_batch_results(
    job_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    job = db.get(BatchJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch job not found")

    txns = db.scalars(
        select(Transaction).where(Transaction.batch_job_id == job_id).order_by(Transaction.id.asc())
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "txn_ref",
            "step",
            "type",
            "amount",
            "nameOrig",
            "nameDest",
            "ml_model_key",
            "ml_probability",
            "ml_score",
            "rule_score",
            "combined_score",
            "risk_level",
            "is_flagged",
            "triggered_rules",
            "top_shap_factor",
        ]
    )
    for t in txns:
        rules_str = "; ".join(r.get("name", "") for r in (t.triggered_rules or []))
        top_shap = (t.shap_explanation or [{}])[0].get("label", "") if t.shap_explanation else ""
        writer.writerow(
            [
                t.txn_ref,
                t.step,
                t.tx_type,
                t.amount,
                t.name_orig,
                t.name_dest,
                t.ml_model_key,
                t.ml_probability,
                t.ml_score,
                t.rule_score,
                t.combined_score,
                t.risk_level,
                t.is_flagged,
                rules_str,
                top_shap,
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={job.job_ref}_scored.csv"},
    )
