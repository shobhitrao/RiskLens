"""ML model registry, evaluation metrics comparison, and activation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, require_roles
from app.models.case import FraudCase
from app.models.ml_model import MLModelRecord
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.platform import MLModelResponse
from app.services.audit_service import record_audit
from app.services.ml_service import ml_manager

router = APIRouter(prefix="/models", tags=["ML Models"])


@router.get("", response_model=list[MLModelResponse], summary="Compare all trained ML models and evaluation metrics")
def list_models(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MLModelResponse]:
    models = db.scalars(
        select(MLModelRecord).order_by(desc(MLModelRecord.is_active), desc(MLModelRecord.pr_auc))
    ).all()
    return [MLModelResponse.model_validate(m) for m in models]


@router.get("/telemetry", summary="Live score calibration histogram and analyst adjudication feedback telemetry")
def get_model_telemetry(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    scores = db.execute(
        select(Transaction.combined_score, Transaction.ml_model_key, Transaction.is_flagged)
    ).all()
    buckets = [{"range": f"{i * 10}–{i * 10 + 10}", "total": 0, "flagged": 0} for i in range(10)]
    model_stats: dict[str, dict[str, float | int]] = {}

    for score, model_key, is_flagged in scores:
        idx = min(9, max(0, int(float(score) // 10)))
        buckets[idx]["total"] += 1
        if is_flagged:
            buckets[idx]["flagged"] += 1
        ms = model_stats.setdefault(model_key, {"count": 0, "flagged": 0, "score_sum": 0.0})
        ms["count"] = int(ms["count"]) + 1
        ms["flagged"] = int(ms["flagged"]) + (1 if is_flagged else 0)
        ms["score_sum"] = float(ms["score_sum"]) + float(score)

    adjudicated_rows = db.execute(
        select(FraudCase.status, Transaction.is_flagged, Transaction.ml_model_key)
        .join(FraudCase.transaction)
        .where(FraudCase.status.in_(["confirmed_fraud", "false_alarm"]))
    ).all()

    confirmed = sum(1 for st, _flg, _mk in adjudicated_rows if st == "confirmed_fraud")
    false_alarm = sum(1 for st, _flg, _mk in adjudicated_rows if st == "false_alarm")
    adjudicated_total = confirmed + false_alarm

    return {
        "total_scored": len(scores),
        "adjudicated_total": adjudicated_total,
        "confirmed_fraud": confirmed,
        "false_alarm": false_alarm,
        "analyst_precision_pct": round((confirmed / adjudicated_total) * 100.0, 1) if adjudicated_total else None,
        "false_alarm_rate_pct": round((false_alarm / adjudicated_total) * 100.0, 1) if adjudicated_total else None,
        "score_histogram": buckets,
        "by_model": [
            {
                "model_key": mk,
                "scored_count": int(st["count"]),
                "flagged_count": int(st["flagged"]),
                "avg_score": round(float(st["score_sum"]) / max(1, int(st["count"])), 1),
            }
            for mk, st in sorted(model_stats.items(), key=lambda x: int(x[1]["count"]), reverse=True)
        ],
    }


@router.post("/{model_key}/activate", response_model=MLModelResponse, summary="Switch active scoring ML model (Admin only)")
def activate_model(
    model_key: str,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> MLModelResponse:
    target = db.scalar(select(MLModelRecord).where(MLModelRecord.model_key == model_key))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found")

    all_models = db.scalars(select(MLModelRecord)).all()
    for m in all_models:
        m.is_active = m.model_key == model_key

    record_audit(
        db,
        action="model.activated",
        resource_type="ml_model",
        resource_id=target.model_key,
        actor=admin,
        ip_address=get_client_ip(request),
        details={"name": target.name, "version": target.version, "pr_auc": target.pr_auc},
        commit=False,
    )
    db.commit()
    db.refresh(target)
    return MLModelResponse.model_validate(target)


@router.post("/sync", response_model=list[MLModelResponse], summary="Reload model registry from trained artifacts (Admin only)")
def sync_models(
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[MLModelResponse]:
    synced = ml_manager.sync_registry_to_db(db, force_reload=True)
    if not synced:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No model_registry.json found in ml/artifacts. Run python -m ml.train first.",
        )
    record_audit(
        db,
        action="model.registry_synced",
        resource_type="ml_model",
        resource_id="registry",
        actor=admin,
        ip_address=get_client_ip(request),
        details={"models_count": len(synced)},
        commit=True,
    )
    return [MLModelResponse.model_validate(m) for m in synced]
