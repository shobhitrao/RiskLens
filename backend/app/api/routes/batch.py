"""CSV batch upload, validation, scoring, job history, and export endpoints."""

from __future__ import annotations

import csv
import hashlib
import io
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, get_demo_sid, workspace_scope_filter
from app.core.rate_limit import enforce_rate_limit
from app.core.security import sanitize_csv_cell
from app.models.batch_job import BatchJob
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.platform import BatchJobResponse
from app.services.audit_service import record_audit
from app.services.ml_service import ml_manager
from app.services.rule_engine import load_enabled_rules
from app.services.scoring import (
    get_active_model,
    get_risk_settings,
    load_active_watchlist,
    score_and_persist_transaction,
    score_transaction_ephemeral,
)

router = APIRouter(prefix="/batch", tags=["Batch Prediction"])

REQUIRED_COLUMNS = {"type", "amount"}
VALID_TYPES = {"PAYMENT", "TRANSFER", "CASH_OUT", "DEBIT", "CASH_IN"}


def _clean_optional_float(val: Any, *, field_name: str, row_num: int) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
        return None
    try:
        parsed = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Row {row_num} has invalid numeric value '{val}' for '{field_name}'") from exc
    if pd.isna(parsed):
        return None
    return parsed


def _clean_optional_int(val: Any, *, field_name: str, row_num: int) -> int | None:
    if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Row {row_num} has invalid integer value '{val}' for '{field_name}'") from exc


def _clean_optional_str(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    return s if s else None


@router.get("/jobs", response_model=list[BatchJobResponse], summary="List CSV batch scoring jobs")
def list_batch_jobs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BatchJobResponse]:
    jobs = db.scalars(
        select(BatchJob)
        .where(workspace_scope_filter(BatchJob, current_user))
        .order_by(desc(BatchJob.created_at))
        .limit(50)
    ).all()
    return [BatchJobResponse.model_validate(j) for j in jobs]


@router.get("/template", summary="Download a sample CSV template compatible with batch upload")
def download_template(_: User = Depends(get_current_user)) -> StreamingResponse:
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


@router.post("/validate", summary="Validate and preview CSV rows before scoring or persisting (Q1)")
async def validate_batch_csv(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .csv files are accepted")

    max_bytes = 10 * 1024 * 1024
    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > max_bytes:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="CSV file exceeds 10 MB limit")
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CSV file is empty")

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    dup_job = db.scalar(
        select(BatchJob).where(
            BatchJob.workspace_id == current_user.workspace_id,
            BatchJob.file_hash == file_hash,
        )
    )

    try:
        df = pd.read_csv(io.BytesIO(raw_bytes))
    except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to parse CSV file. Ensure valid UTF-8 CSV format.") from exc

    if df.empty:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV contains header but no rows")

    settings = get_settings()
    is_demo = current_user.role == "demo"
    max_rows = settings.demo_max_batch_rows if is_demo else settings.max_batch_upload_rows
    if len(df) > max_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV has {len(df)} rows; maximum allowed per batch is {max_rows}",
        )

    detected_columns = [str(c) for c in df.columns]
    missing_cols = sorted(REQUIRED_COLUMNS - set(detected_columns))

    field_errors: list[dict[str, Any]] = []
    valid_rows = 0
    error_row_nums: set[int] = set()
    pre_eligible = 0
    post_eligible = 0
    missing_step_count = 0
    missing_old_org_count = 0
    missing_new_org_count = 0
    missing_new_dest_count = 0
    seen_refs: set[str] = set()
    duplicate_refs: list[str] = []

    if not missing_cols:
        for idx, row in df.iterrows():
            row_num = int(idx) + 1
            row_has_err = False

            tx_type = str(row.get("type", "")).upper().strip()
            if tx_type not in VALID_TYPES:
                field_errors.append({"row": row_num, "field": "type", "error": f"Unsupported type '{tx_type}'"})
                row_has_err = True

            try:
                amt = _clean_optional_float(row.get("amount"), field_name="amount", row_num=row_num)
                if amt is None or amt <= 0:
                    field_errors.append({"row": row_num, "field": "amount", "error": "Amount must be > 0"})
                    row_has_err = True
            except ValueError as exc:
                field_errors.append({"row": row_num, "field": "amount", "error": str(exc)})
                row_has_err = True

            try:
                st = _clean_optional_int(row.get("step"), field_name="step", row_num=row_num)
                if st is None:
                    missing_step_count += 1
            except ValueError as exc:
                field_errors.append({"row": row_num, "field": "step", "error": str(exc)})
                row_has_err = True

            try:
                old_org = _clean_optional_float(row.get("oldbalanceOrg"), field_name="oldbalanceOrg", row_num=row_num)
                if old_org is None:
                    missing_old_org_count += 1
            except ValueError as exc:
                field_errors.append({"row": row_num, "field": "oldbalanceOrg", "error": str(exc)})
                row_has_err = True

            new_org = None
            try:
                new_org = _clean_optional_float(row.get("newbalanceOrig"), field_name="newbalanceOrig", row_num=row_num)
                if new_org is None:
                    missing_new_org_count += 1
            except ValueError as exc:
                field_errors.append({"row": row_num, "field": "newbalanceOrig", "error": str(exc)})
                row_has_err = True

            new_dest = None
            try:
                new_dest = _clean_optional_float(row.get("newbalanceDest"), field_name="newbalanceDest", row_num=row_num)
                if new_dest is None:
                    missing_new_dest_count += 1
            except ValueError as exc:
                field_errors.append({"row": row_num, "field": "newbalanceDest", "error": str(exc)})
                row_has_err = True

            if "isFraud" in df.columns:
                try:
                    lbl = _clean_optional_int(row.get("isFraud"), field_name="isFraud", row_num=row_num)
                    if lbl is not None and lbl not in (0, 1):
                        field_errors.append({"row": row_num, "field": "isFraud", "error": f"Invalid label '{lbl}' (expected 0 or 1)"})
                        row_has_err = True
                except ValueError as exc:
                    field_errors.append({"row": row_num, "field": "isFraud", "error": str(exc)})
                    row_has_err = True

            ref_val = _clean_optional_str(row.get("txn_ref"))
            if ref_val:
                if ref_val in seen_refs:
                    duplicate_refs.append(ref_val)
                    field_errors.append({"row": row_num, "field": "txn_ref", "error": f"Duplicate reference '{ref_val}'"})
                    row_has_err = True
                seen_refs.add(ref_val)

            if row_has_err:
                error_row_nums.add(row_num)
            else:
                valid_rows += 1
                if new_org is not None and new_dest is not None:
                    post_eligible += 1
                else:
                    pre_eligible += 1

    err_buf = io.StringIO()
    err_writer = csv.writer(err_buf)
    err_writer.writerow(["row", "field", "error"])
    for fe in field_errors:
        err_writer.writerow([fe["row"], sanitize_csv_cell(fe["field"]), sanitize_csv_cell(fe["error"])])

    return {
        "filename": re.sub(r"[\x00-\x1f\x7f]", "", Path(file.filename).name)[:255],
        "file_hash": file_hash,
        "is_duplicate_submission": dup_job is not None,
        "duplicate_job_ref": dup_job.job_ref if dup_job else None,
        "detected_columns": detected_columns,
        "missing_required_columns": missing_cols,
        "total_rows": len(df),
        "valid_rows": valid_rows,
        "error_rows": len(error_row_nums),
        "duplicate_refs": duplicate_refs[:20],
        "pre_payment_eligible_rows": pre_eligible,
        "post_payment_eligible_rows": post_eligible,
        "assumed_values_summary": {
            "missing_step_defaulted_to_14": missing_step_count,
            "missing_oldbalanceOrg_count": missing_old_org_count,
            "missing_newbalanceOrig_count": missing_new_org_count,
            "missing_newbalanceDest_count": missing_new_dest_count,
        },
        "field_errors": field_errors[:100],
        "error_report_csv": err_buf.getvalue() if field_errors else "",
    }


@router.post("/upload", response_model=BatchJobResponse, status_code=status.HTTP_201_CREATED, summary="Upload CSV and execute persisted batch fraud prediction")
async def upload_batch_csv(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchJobResponse:
    is_demo = current_user.role == "demo"
    if is_demo:
        enforce_rate_limit(
            request,
            scope="demo_batch",
            max_requests=5,
            subject=get_demo_sid(current_user),
        )

    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .csv files are accepted")

    clean_filename = re.sub(r"[\x00-\x1f\x7f]", "", Path(file.filename).name)[:255] or "upload.csv"
    max_bytes = 10 * 1024 * 1024
    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > max_bytes:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="CSV file exceeds 10 MB limit")
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CSV file is empty")

    try:
        df = pd.read_csv(io.BytesIO(raw_bytes))
    except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to parse CSV file. Ensure valid UTF-8 CSV format.") from exc

    if df.empty:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV contains header but no rows")

    settings = get_settings()
    max_rows = settings.demo_max_batch_rows if is_demo else settings.max_batch_upload_rows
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

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    job_ref = f"BATCH-{uuid.uuid4().hex[:8].upper()}"
    if not is_demo:
        job = BatchJob(
            job_ref=job_ref,
            filename=clean_filename,
            status="processing",
            total_rows=len(df),
            workspace_id=current_user.workspace_id,
            file_hash=file_hash,
            uploaded_by_id=current_user.id,
        )
        db.add(job)
        db.flush()

    records: list[dict[str, Any]] = []
    for idx, row in df.iterrows():
        row_num = int(idx) + 1
        tx_type = str(row.get("type", "PAYMENT")).upper().strip()
        if tx_type not in VALID_TYPES:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Row {row_num} has unsupported transaction type '{tx_type}'. Allowed: {sorted(VALID_TYPES)}",
            )
        try:
            amount = _clean_optional_float(row.get("amount"), field_name="amount", row_num=row_num)
            if amount is None or amount <= 0:
                raise ValueError(f"Row {row_num} has invalid amount '{row.get('amount')}'")
            parsed_step = _clean_optional_int(row.get("step"), field_name="step", row_num=row_num)
            old_org = _clean_optional_float(row.get("oldbalanceOrg"), field_name="oldbalanceOrg", row_num=row_num)
            new_org = _clean_optional_float(row.get("newbalanceOrig"), field_name="newbalanceOrig", row_num=row_num)
            old_dest = _clean_optional_float(row.get("oldbalanceDest"), field_name="oldbalanceDest", row_num=row_num)
            new_dest = _clean_optional_float(row.get("newbalanceDest"), field_name="newbalanceDest", row_num=row_num)
            usual_amt = _clean_optional_float(row.get("usual_amount"), field_name="usual_amount", row_num=row_num)
            txns_10m = _clean_optional_int(row.get("txns_last_10m"), field_name="txns_last_10m", row_num=row_num)
            actual_label = (
                _clean_optional_int(row.get("isFraud"), field_name="isFraud", row_num=row_num)
                if "isFraud" in df.columns
                else None
            )
        except ValueError as exc:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        rec: dict[str, Any] = {
            "step": parsed_step if parsed_step is not None else 14,
            "type": tx_type,
            "amount": amount,
            "nameOrig": _clean_optional_str(row.get("nameOrig")) or f"C{100000000 + int(idx)}",
            "oldbalanceOrg": old_org if old_org is not None else 0.0,
            "newbalanceOrig": new_org,
            "nameDest": _clean_optional_str(row.get("nameDest")) or f"C{200000000 + int(idx)}",
            "oldbalanceDest": old_dest if old_dest is not None else 0.0,
            "newbalanceDest": new_dest,
            "usual_amount": usual_amt,
            "location": _clean_optional_str(row.get("location")),
            "usual_location": _clean_optional_str(row.get("usual_location")),
            "device_type": _clean_optional_str(row.get("device_type")),
            "txns_last_10m": txns_10m,
            "merchant_familiarity": _clean_optional_str(row.get("merchant_familiarity")),
            "merchant_name": _clean_optional_str(row.get("merchant_name")),
            "actual_label": actual_label,
        }
        records.append(rec)

    active_model = get_active_model(db)
    enabled_rules = load_enabled_rules(db)
    risk_settings = get_risk_settings(db)
    active_watchlist = load_active_watchlist(db)

    ml_outputs = ml_manager.predict_batch(records, active_model, top_k=6)

    flagged = high = med = low = 0
    score_sum = 0.0
    for rec, ml_out in zip(records, ml_outputs):
        if is_demo:
            txn_dict = score_transaction_ephemeral(
                db,
                rec,
                source="batch_csv",
                is_simulated=False,
                actual_label=rec.get("actual_label"),
                precomputed_ml=ml_out,
                cached_rules=enabled_rules,
                cached_settings=risk_settings,
                cached_model=active_model,
                cached_watchlist=active_watchlist,
            )
            score_sum += float(txn_dict["combined_score"])
            if txn_dict["is_flagged"]:
                flagged += 1
            if txn_dict["risk_level"] == "high":
                high += 1
            elif txn_dict["risk_level"] == "medium":
                med += 1
            else:
                low += 1
        else:
            txn = score_and_persist_transaction(
                db,
                rec,
                source="batch_csv",
                is_simulated=False,
                workspace_id=current_user.workspace_id,
                visibility="private",
                created_by_id=current_user.id,
                batch_job_id=job.id,
                actual_label=rec.get("actual_label"),
                commit=False,
                precomputed_ml=ml_out,
                cached_rules=enabled_rules,
                cached_settings=risk_settings,
                cached_model=active_model,
                cached_watchlist=active_watchlist,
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

    avg_score = round(score_sum / max(1, len(records)), 2)
    if is_demo:
        return BatchJobResponse(
            id=0,
            job_ref=f"DEMO-{job_ref}",
            filename=clean_filename,
            status="completed",
            total_rows=len(records),
            flagged_count=flagged,
            high_risk_count=high,
            medium_risk_count=med,
            low_risk_count=low,
            avg_score=avg_score,
            created_at=datetime.now(UTC),
        )

    job.status = "completed"
    job.flagged_count = flagged
    job.high_risk_count = high
    job.medium_risk_count = med
    job.low_risk_count = low
    job.avg_score = avg_score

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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    job = db.scalar(
        select(BatchJob).where(
            BatchJob.id == job_id,
            workspace_scope_filter(BatchJob, current_user),
        )
    )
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
                sanitize_csv_cell(t.txn_ref),
                t.step,
                sanitize_csv_cell(t.tx_type),
                t.amount,
                sanitize_csv_cell(t.name_orig),
                sanitize_csv_cell(t.name_dest),
                sanitize_csv_cell(t.ml_model_key),
                t.ml_probability,
                t.ml_score,
                t.rule_score,
                t.combined_score,
                sanitize_csv_cell(t.risk_level),
                t.is_flagged,
                sanitize_csv_cell(rules_str),
                sanitize_csv_cell(top_shap),
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={job.job_ref}_scored.csv"},
    )
