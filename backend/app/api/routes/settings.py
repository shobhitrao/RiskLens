"""Configurable risk thresholds and fraud rule engine settings endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, require_roles, workspace_scope_filter
from app.models.rule import FraudRule
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.platform import (
    FraudRuleResponse,
    FraudRuleUpdateRequest,
    RiskSettingsResponse,
    RiskSettingsUpdateRequest,
    ThresholdImpactRequest,
)
from app.services.audit_service import record_audit
from app.services.scoring import (
    evaluate_policy_decision,
    get_active_model,
    get_risk_settings,
)

router = APIRouter(prefix="/settings", tags=["Settings & Rules"])


@router.get("/risk", response_model=RiskSettingsResponse, summary="Get risk thresholds and hybrid scoring configuration")
def read_risk_settings(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskSettingsResponse:
    return RiskSettingsResponse.model_validate(get_risk_settings(db))


@router.put("/risk", response_model=RiskSettingsResponse, summary="Update risk thresholds and scoring weights (Admin only)")
def update_risk_settings(
    payload: RiskSettingsUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> RiskSettingsResponse:
    settings = get_risk_settings(db)
    new_med = payload.medium_risk_threshold if payload.medium_risk_threshold is not None else settings.medium_risk_threshold
    new_high = payload.high_risk_threshold if payload.high_risk_threshold is not None else settings.high_risk_threshold
    if new_med >= new_high:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="medium_risk_threshold must be strictly less than high_risk_threshold",
        )

    changes: dict = {}
    for field_name in (
        "medium_risk_threshold",
        "high_risk_threshold",
        "ml_weight",
        "auto_create_case_for_high",
        "auto_flag_on_ml_threshold",
        "live_interval_seconds",
        "live_fraud_rate",
    ):
        val = getattr(payload, field_name)
        if val is not None:
            changes[field_name] = {"from": getattr(settings, field_name), "to": val}
            setattr(settings, field_name, val)

    if payload.clear_ml_threshold_override:
        changes["ml_threshold_override"] = {"from": settings.ml_threshold_override, "to": None}
        settings.ml_threshold_override = None
    elif payload.ml_threshold_override is not None:
        changes["ml_threshold_override"] = {"from": settings.ml_threshold_override, "to": payload.ml_threshold_override}
        settings.ml_threshold_override = payload.ml_threshold_override

    record_audit(
        db,
        action="settings.risk_updated",
        resource_type="risk_settings",
        resource_id="1",
        actor=admin,
        ip_address=get_client_ip(request),
        details=changes,
        commit=False,
    )
    db.commit()
    db.refresh(settings)
    return RiskSettingsResponse.model_validate(settings)


@router.post("/simulate-impact", summary="Backtest threshold and ML weight changes without mutating settings")
def simulate_threshold_impact(
    payload: ThresholdImpactRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.medium_risk_threshold >= payload.high_risk_threshold:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="medium_risk_threshold must be strictly less than high_risk_threshold",
        )

    active_model = get_active_model(db)
    fallback_opt_thr = float(active_model.optimal_threshold) if active_model else 0.5

    rows = db.execute(
        select(
            Transaction.ml_score,
            Transaction.ml_probability,
            Transaction.rule_score,
            Transaction.ml_model_key,
            Transaction.risk_level,
            Transaction.is_flagged,
            Transaction.actual_label,
            Transaction.decision_snapshot,
        ).where(workspace_scope_filter(Transaction, current_user))
    ).all()

    cur_dist = {"low": 0, "medium": 0, "high": 0}
    proj_dist = {"low": 0, "medium": 0, "high": 0}
    cur_flagged = 0
    proj_flagged = 0

    cur_tp = cur_fp = cur_fn = 0
    proj_tp = proj_fp = proj_fn = 0
    labeled_count = 0
    replayable_count = 0
    non_replayable_count = 0

    for ml_score, ml_prob, rule_score, model_key, cur_level, cur_flag, actual_label, snap in rows:
        if not isinstance(snap, dict) or "ml_weight" not in snap or "optimal_threshold" not in snap:
            non_replayable_count += 1
            continue

        replayable_count += 1
        snap_has_model = bool(snap.get("has_active_model", model_key != "unavailable"))
        snap_opt_thr = float(snap.get("optimal_threshold", fallback_opt_thr))
        snap_watch_flag = bool(snap.get("watchlist_forced_flag", False))

        # 1. Exact historical policy replay (must reproduce original flag & risk_level)
        _, replay_level, replay_flag, _, _ = evaluate_policy_decision(
            ml_score=float(snap.get("ml_score", ml_score)),
            ml_probability=float(snap.get("ml_probability", ml_prob)),
            rule_score=float(snap.get("rule_score", rule_score)),
            optimal_threshold=snap_opt_thr,
            medium_risk_threshold=float(snap.get("medium_risk_threshold", 35.0)),
            high_risk_threshold=float(snap.get("high_risk_threshold", 70.0)),
            ml_weight=float(snap.get("ml_weight", 0.65)),
            ml_threshold_override=snap.get("ml_threshold_override"),
            auto_flag_on_ml_threshold=bool(snap.get("auto_flag_on_ml_threshold", True)),
            has_active_model=snap_has_model,
            watchlist_forced_flag=snap_watch_flag,
        )

        cur_dist[replay_level] = cur_dist.get(replay_level, 0) + 1
        if replay_flag:
            cur_flagged += 1

        # 2. Proposed policy simulation using stored historical ML & rule outputs
        _, proj_level, proj_flag, _, _ = evaluate_policy_decision(
            ml_score=float(snap.get("ml_score", ml_score)),
            ml_probability=float(snap.get("ml_probability", ml_prob)),
            rule_score=float(snap.get("rule_score", rule_score)),
            optimal_threshold=snap_opt_thr,
            medium_risk_threshold=payload.medium_risk_threshold,
            high_risk_threshold=payload.high_risk_threshold,
            ml_weight=payload.ml_weight,
            ml_threshold_override=payload.ml_threshold_override,
            auto_flag_on_ml_threshold=payload.auto_flag_on_ml_threshold,
            has_active_model=snap_has_model,
            watchlist_forced_flag=snap_watch_flag,
        )
        proj_dist[proj_level] = proj_dist.get(proj_level, 0) + 1
        if proj_flag:
            proj_flagged += 1

        if actual_label is not None:
            labeled_count += 1
            is_fraud = int(actual_label) == 1
            if replay_flag and is_fraud:
                cur_tp += 1
            elif replay_flag and not is_fraud:
                cur_fp += 1
            elif not replay_flag and is_fraud:
                cur_fn += 1

            if proj_flag and is_fraud:
                proj_tp += 1
            elif proj_flag and not is_fraud:
                proj_fp += 1
            elif not proj_flag and is_fraud:
                proj_fn += 1

    def _safe_rate(num: int, den: int) -> float | None:
        return round((num / den) * 100.0, 1) if den > 0 else None

    total_rows = len(rows)
    coverage_pct = round((replayable_count / total_rows) * 100.0, 1) if total_rows > 0 else 100.0

    return {
        "total_evaluated": replayable_count,
        "total_records": total_rows,
        "non_replayable_count": non_replayable_count,
        "coverage_pct": coverage_pct,
        "current_flagged": cur_flagged,
        "projected_flagged": proj_flagged,
        "delta_flagged": proj_flagged - cur_flagged,
        "current_distribution": cur_dist,
        "projected_distribution": proj_dist,
        "labeled_count": labeled_count,
        "current_precision_pct": _safe_rate(cur_tp, cur_tp + cur_fp),
        "projected_precision_pct": _safe_rate(proj_tp, proj_tp + proj_fp),
        "current_recall_pct": _safe_rate(cur_tp, cur_tp + cur_fn),
        "projected_recall_pct": _safe_rate(proj_tp, proj_tp + proj_fn),
    }


@router.get("/rules", response_model=list[FraudRuleResponse], summary="List configurable fraud detection rules")
def list_rules(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FraudRuleResponse]:
    rules = db.scalars(select(FraudRule).order_by(FraudRule.id.asc())).all()
    return [FraudRuleResponse.model_validate(r) for r in rules]


@router.patch("/rules/{rule_id}", response_model=FraudRuleResponse, summary="Update fraud rule weight, params, or enabled state (Admin only)")
def update_rule(
    rule_id: int,
    payload: FraudRuleUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> FraudRuleResponse:
    rule = db.get(FraudRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    changes: dict = {}
    if payload.points is not None:
        changes["points"] = {"from": rule.points, "to": payload.points}
        rule.points = payload.points
    if payload.is_enabled is not None:
        changes["is_enabled"] = {"from": rule.is_enabled, "to": payload.is_enabled}
        rule.is_enabled = payload.is_enabled
    if payload.params is not None:
        changes["params"] = payload.params
        rule.params = payload.params

    record_audit(
        db,
        action="rule.updated",
        resource_type="fraud_rule",
        resource_id=rule.code,
        actor=admin,
        ip_address=get_client_ip(request),
        details=changes,
        commit=False,
    )
    db.commit()
    db.refresh(rule)
    return FraudRuleResponse.model_validate(rule)
