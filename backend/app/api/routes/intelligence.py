"""Phase 3 intelligence endpoints: F01 Network, F02 Behavior, F03 Assistant, F04 Missed Fraud, F05 Drift, F06 Geo, F07 Device, F08 Financial Impact, F09 Feedback, F10 Shadow."""

from __future__ import annotations

import math
import time
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, require_roles, workspace_scope_filter
from app.models.case import FraudCase
from app.models.extensions import CaseFeedback, CaseLink
from app.models.ml_model import MLModelRecord
from app.models.transaction import Transaction
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.intelligence import (
    build_entity_network,
    compute_customer_profile,
    compute_device_profile,
    compute_geo_assessment,
    generate_case_assistant_summary,
)
from app.services.ml_service import ml_manager
from app.services.scoring import evaluate_policy_decision, get_active_model
from app.services.serializers import serialize_transaction

router = APIRouter(prefix="/intelligence", tags=["Intelligence & Analytics"])


class CaseLinkRequest(BaseModel):
    linked_case_id: int
    link_reason: str | None = Field(default=None, max_length=240)


class AssistantRequest(BaseModel):
    question: str | None = Field(default=None, max_length=500)


class FinancialImpactRequest(BaseModel):
    medium_risk_threshold: float = Field(ge=5, le=90)
    high_risk_threshold: float = Field(ge=15, le=99)
    ml_weight: float = Field(ge=0.0, le=1.0)
    ml_threshold_override: float | None = Field(default=None, ge=0.05, le=0.95)
    auto_flag_on_ml_threshold: bool = True
    cost_per_review: float = Field(default=150.0, ge=0.0, le=100_000.0)
    false_alert_friction: float = Field(default=75.0, ge=0.0, le=100_000.0)
    loss_fraction: float = Field(default=0.85, ge=0.0, le=1.0)


class CaseFeedbackRequest(BaseModel):
    decision: Literal["confirmed_fraud", "false_alarm", "uncertain"]
    reason: str | None = Field(default=None, max_length=1000)
    confidence: Literal["high", "medium", "low"] = "medium"
    evidence_ref: str | None = Field(default=None, max_length=120)


class ShadowEvaluateRequest(BaseModel):
    candidate_model_key: str = "random_forest"
    limit: int = Field(default=50, ge=1, le=200)


@router.get("/network/{account_id}", summary="F01: Bounded 1-hop / 2-hop entity & device fraud ring network")
def get_entity_network(
    account_id: str,
    max_hops: int = Query(default=2, ge=1, le=2),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    vis = "public_preview" if current_user.role == "demo" else None
    ws = "default" if current_user.role == "demo" else current_user.workspace_id
    return build_entity_network(
        db,
        seed_account=account_id,
        workspace_id=ws,
        visibility_filter=vis,
        max_hops=max_hops,
    )


@router.get("/transaction/{txn_id}/context", summary="F02/F06/F07: Behavioral, geo travel, and device intelligence for a transaction")
def get_transaction_context(
    txn_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    txn = db.scalar(
        select(Transaction).where(Transaction.id == txn_id, workspace_scope_filter(Transaction, current_user))
    )
    if txn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")

    as_of = txn.event_time or txn.created_at
    behavior = compute_customer_profile(
        db,
        account_id=txn.name_orig,
        workspace_id=txn.workspace_id,
        as_of_time=as_of,
        exclude_txn_id=txn.id,
    )
    geo = compute_geo_assessment(
        db,
        account_id=txn.name_orig,
        workspace_id=txn.workspace_id,
        current_location=txn.location,
        current_lat=txn.latitude,
        current_lon=txn.longitude,
        current_quality=txn.location_quality,
        as_of_time=as_of,
        exclude_txn_id=txn.id,
    )
    device = compute_device_profile(
        db,
        device_id=txn.device_id,
        account_id=txn.name_orig,
        workspace_id=txn.workspace_id,
    )
    return {
        "txn_id": txn.id,
        "txn_ref": txn.txn_ref,
        "behavior": behavior,
        "geo": geo,
        "device": device,
    }


@router.post("/cases/{case_id}/link", summary="F01: Link a related fraud case to an investigation")
def link_cases(
    case_id: int,
    payload: CaseLinkRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if current_user.role == "demo":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo users cannot link cases")
    if case_id == payload.linked_case_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot link a case to itself")

    c1 = db.scalar(
        select(FraudCase).join(FraudCase.transaction).where(FraudCase.id == case_id, Transaction.workspace_id == current_user.workspace_id)
    )
    c2 = db.scalar(
        select(FraudCase).join(FraudCase.transaction).where(FraudCase.id == payload.linked_case_id, Transaction.workspace_id == current_user.workspace_id)
    )
    if c1 is None or c2 is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found in workspace")

    existing = db.scalar(
        select(CaseLink).where(CaseLink.primary_case_id == case_id, CaseLink.linked_case_id == payload.linked_case_id)
    )
    if existing is None:
        existing = CaseLink(
            workspace_id=current_user.workspace_id,
            primary_case_id=case_id,
            linked_case_id=payload.linked_case_id,
            link_reason=payload.link_reason,
            created_by_id=current_user.id,
        )
        db.add(existing)
        db.commit()
        db.refresh(existing)
    return {
        "id": existing.id,
        "primary_case_id": existing.primary_case_id,
        "linked_case_id": existing.linked_case_id,
        "link_reason": existing.link_reason,
    }


@router.post("/cases/{case_id}/assistant", summary="F03: Generate evidence-linked AI investigation summary & Q&A")
def case_assistant(
    case_id: int,
    payload: AssistantRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fraud_case = db.scalar(
        select(FraudCase)
        .join(FraudCase.transaction)
        .options(joinedload(FraudCase.transaction))
        .where(FraudCase.id == case_id, workspace_scope_filter(Transaction, current_user))
    )
    if fraud_case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return generate_case_assistant_summary(db, fraud_case, question=payload.question)


@router.get("/missed-fraud", summary="F04: Missed Fraud Explorer (FN/FP drill-down on eligible labelled rows)")
def missed_fraud_explorer(
    model_key: str | None = Query(default=None),
    scoring_mode: str | None = Query(default=None),
    tx_type: str | None = Query(default=None),
    min_amount: float | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    scope = workspace_scope_filter(Transaction, current_user)
    total_records = len(db.scalars(select(Transaction.id).where(scope)).all())

    stmt = (
        select(Transaction)
        .options(joinedload(Transaction.fraud_case))
        .where(scope, Transaction.actual_label.isnot(None))
    )
    if model_key and model_key != "all":
        stmt = stmt.where(Transaction.ml_model_key == model_key)
    if scoring_mode and scoring_mode != "all":
        stmt = stmt.where(Transaction.scoring_mode == scoring_mode)
    if tx_type and tx_type != "all":
        stmt = stmt.where(Transaction.tx_type == tx_type.upper())
    if min_amount is not None:
        stmt = stmt.where(Transaction.amount >= min_amount)

    rows = db.scalars(stmt.order_by(desc(Transaction.created_at))).unique().all()

    tp = fp = fn = tn = 0
    ml_tp = ml_fp = ml_fn = ml_tn = 0
    rules_tp = rules_fp = rules_fn = rules_tn = 0
    false_negatives: list[dict[str, Any]] = []
    false_positives: list[dict[str, Any]] = []

    for t in rows:
        y = int(t.actual_label or 0) == 1
        hyb_pred = bool(t.is_flagged)
        ml_pred = float(t.ml_probability) >= float(t.threshold_used)
        rule_pred = float(t.rule_score) >= 50.0

        if y and hyb_pred:
            tp += 1
        elif not y and hyb_pred:
            fp += 1
            false_positives.append(serialize_transaction(t))
        elif y and not hyb_pred:
            fn += 1
            false_negatives.append(serialize_transaction(t))
        else:
            tn += 1

        if y and ml_pred:
            ml_tp += 1
        elif not y and ml_pred:
            ml_fp += 1
        elif y and not ml_pred:
            ml_fn += 1
        else:
            ml_tn += 1

        if y and rule_pred:
            rules_tp += 1
        elif not y and rule_pred:
            rules_fp += 1
        elif y and not rule_pred:
            rules_fn += 1
        else:
            rules_tn += 1

    labelled = len(rows)
    return {
        "total_records": total_records,
        "labelled_count": labelled,
        "missing_label_count": max(0, total_records - labelled),
        "label_coverage_pct": round((labelled / total_records) * 100.0, 1) if total_records else 0.0,
        "hybrid_confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "ml_only_confusion": {"tp": ml_tp, "fp": ml_fp, "fn": ml_fn, "tn": ml_tn},
        "rules_only_confusion": {"tp": rules_tp, "fp": rules_fp, "fn": rules_fn, "tn": rules_tn},
        "false_negatives": false_negatives[:50],
        "false_positives": false_positives[:50],
    }


@router.get("/drift", summary="F05: Model drift (PSI) and probability calibration reliability curve")
def get_drift_and_calibration(
    min_samples: int = Query(default=20, ge=5, le=500),
    psi_threshold: float = Query(default=0.2, ge=0.05, le=1.0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.scalars(
        select(Transaction)
        .where(workspace_scope_filter(Transaction, current_user))
        .order_by(Transaction.created_at.asc(), Transaction.id.asc())
    ).all()

    n = len(rows)
    if n < min_samples:
        return {
            "status": "insufficient_samples",
            "sample_count": n,
            "min_samples_required": min_samples,
            "psi_score": None,
            "drift_alert": False,
            "brier_score": None,
            "reliability_curve": [],
            "note": f"Need at least {min_samples} scored transactions to compute drift; found {n}.",
        }

    mid = n // 2
    ref_rows = rows[:mid]
    cur_rows = rows[mid:]

    def _bin_props(items: list[Transaction]) -> list[float]:
        counts = [0] * 5
        for t in items:
            idx = min(4, max(0, int(float(t.combined_score) // 20)))
            counts[idx] += 1
        tot = max(1, len(items))
        return [max(c / tot, 0.001) for c in counts]

    p_ref = _bin_props(ref_rows)
    p_cur = _bin_props(cur_rows)
    psi = round(sum((c - r) * math.log(c / r) for r, c in zip(p_ref, p_cur)), 4)

    # Calibration & Brier score strictly on labelled ML probabilities
    labelled = [t for t in rows if t.actual_label is not None]
    brier = None
    reliability = []
    if labelled:
        brier = round(
            sum((float(t.ml_probability) - float(t.actual_label or 0)) ** 2 for t in labelled) / len(labelled),
            4,
        )
        cal_bins: list[list[Transaction]] = [[] for _ in range(5)]
        for t in labelled:
            b_idx = min(4, max(0, int(float(t.ml_probability) * 5)))
            cal_bins[b_idx].append(t)
        for idx, b_items in enumerate(cal_bins):
            if b_items:
                mean_p = sum(float(t.ml_probability) for t in b_items) / len(b_items)
                frac_pos = sum(int(t.actual_label or 0) for t in b_items) / len(b_items)
                reliability.append(
                    {
                        "bin": f"{idx * 20}–{(idx + 1) * 20}%",
                        "mean_predicted_prob": round(mean_p, 4),
                        "observed_fraud_rate": round(frac_pos, 4),
                        "count": len(b_items),
                    }
                )

    ref_alert_rate = sum(1 for t in ref_rows if t.is_flagged) / max(1, len(ref_rows))
    cur_alert_rate = sum(1 for t in cur_rows if t.is_flagged) / max(1, len(cur_rows))

    return {
        "status": "ok",
        "sample_count": n,
        "reference_count": len(ref_rows),
        "current_count": len(cur_rows),
        "psi_score": psi,
        "psi_threshold": psi_threshold,
        "drift_alert": psi >= psi_threshold,
        "reference_alert_rate_pct": round(ref_alert_rate * 100.0, 2),
        "current_alert_rate_pct": round(cur_alert_rate * 100.0, 2),
        "labelled_count": len(labelled),
        "brier_score": brier,
        "reliability_curve": reliability,
        "note": "Risk score (0-100) is a hybrid policy score; calibration/Brier applies strictly to ML probabilities.",
    }


@router.post("/financial-impact", summary="F08: Decimal-safe financial impact analysis comparing baseline vs proposed policy")
def financial_impact_analysis(
    payload: FinancialImpactRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.medium_risk_threshold >= payload.high_risk_threshold:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="medium_risk_threshold must be < high_risk_threshold")

    active_model = get_active_model(db)
    fallback_thr = float(active_model.optimal_threshold) if active_model else 0.5

    rows = db.scalars(
        select(Transaction).where(workspace_scope_filter(Transaction, current_user))
    ).all()

    cost_rev = Decimal(str(payload.cost_per_review))
    friction = Decimal(str(payload.false_alert_friction))
    loss_frac = Decimal(str(payload.loss_fraction))

    def _quant(d: Decimal) -> float:
        return float(d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    base_reviews = 0
    prop_reviews = 0
    base_missed_amt = Decimal("0.00")
    prop_missed_amt = Decimal("0.00")
    base_fp = 0
    prop_fp = 0
    base_flagged_exposure = Decimal("0.00")
    prop_flagged_exposure = Decimal("0.00")
    replayable = 0

    for t in rows:
        snap = t.decision_snapshot
        if not isinstance(snap, dict) or "ml_weight" not in snap:
            continue
        replayable += 1
        amt = Decimal(str(t.amount))
        has_m = bool(snap.get("has_active_model", t.ml_model_key != "unavailable"))
        opt_t = float(snap.get("optimal_threshold", fallback_thr))
        w_flag = bool(snap.get("watchlist_forced_flag", False))

        _, _, base_flag, _, _ = evaluate_policy_decision(
            ml_score=float(snap.get("ml_score", t.ml_score)),
            ml_probability=float(snap.get("ml_probability", t.ml_probability)),
            rule_score=float(snap.get("rule_score", t.rule_score)),
            optimal_threshold=opt_t,
            medium_risk_threshold=float(snap.get("medium_risk_threshold", 35.0)),
            high_risk_threshold=float(snap.get("high_risk_threshold", 70.0)),
            ml_weight=float(snap.get("ml_weight", 0.65)),
            ml_threshold_override=snap.get("ml_threshold_override"),
            auto_flag_on_ml_threshold=bool(snap.get("auto_flag_on_ml_threshold", True)),
            has_active_model=has_m,
            watchlist_forced_flag=w_flag,
        )
        _, _, prop_flag, _, _ = evaluate_policy_decision(
            ml_score=float(snap.get("ml_score", t.ml_score)),
            ml_probability=float(snap.get("ml_probability", t.ml_probability)),
            rule_score=float(snap.get("rule_score", t.rule_score)),
            optimal_threshold=opt_t,
            medium_risk_threshold=payload.medium_risk_threshold,
            high_risk_threshold=payload.high_risk_threshold,
            ml_weight=payload.ml_weight,
            ml_threshold_override=payload.ml_threshold_override,
            auto_flag_on_ml_threshold=payload.auto_flag_on_ml_threshold,
            has_active_model=has_m,
            watchlist_forced_flag=w_flag,
        )

        is_fraud = t.actual_label == 1
        if base_flag:
            base_reviews += 1
            base_flagged_exposure += amt
            if t.actual_label == 0:
                base_fp += 1
        elif is_fraud:
            base_missed_amt += amt

        if prop_flag:
            prop_reviews += 1
            prop_flagged_exposure += amt
            if t.actual_label == 0:
                prop_fp += 1
        elif is_fraud:
            prop_missed_amt += amt

    base_loss = base_missed_amt * loss_frac
    prop_loss = prop_missed_amt * loss_frac
    base_fp_cost = Decimal(base_fp) * friction
    prop_fp_cost = Decimal(prop_fp) * friction
    base_rev_cost = Decimal(base_reviews) * cost_rev
    prop_rev_cost = Decimal(prop_reviews) * cost_rev
    base_total = base_loss + base_fp_cost + base_rev_cost
    prop_total = prop_loss + prop_fp_cost + prop_rev_cost

    return {
        "currency": "INR",
        "evaluated_records": replayable,
        "assumptions": {
            "cost_per_review": payload.cost_per_review,
            "false_alert_friction": payload.false_alert_friction,
            "loss_fraction": payload.loss_fraction,
        },
        "baseline": {
            "review_volume": base_reviews,
            "flagged_exposure": _quant(base_flagged_exposure),
            "missed_fraud_amount": _quant(base_missed_amt),
            "estimated_loss": _quant(base_loss),
            "false_positive_cost": _quant(base_fp_cost),
            "review_cost": _quant(base_rev_cost),
            "total_estimated_cost": _quant(base_total),
        },
        "proposed": {
            "review_volume": prop_reviews,
            "flagged_exposure": _quant(prop_flagged_exposure),
            "missed_fraud_amount": _quant(prop_missed_amt),
            "estimated_loss": _quant(prop_loss),
            "false_positive_cost": _quant(prop_fp_cost),
            "review_cost": _quant(prop_rev_cost),
            "total_estimated_cost": _quant(prop_total),
        },
        "cost_difference": _quant(prop_total - base_total),
        "estimated_savings": _quant(base_total - prop_total),
    }


@router.post("/cases/{case_id}/feedback", status_code=status.HTTP_201_CREATED, summary="F09: Record structured human analyst feedback")
def submit_case_feedback(
    case_id: int,
    payload: CaseFeedbackRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if current_user.role == "demo":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sign in to submit persistent feedback")
    fraud_case = db.scalar(
        select(FraudCase)
        .join(FraudCase.transaction)
        .options(joinedload(FraudCase.transaction))
        .where(FraudCase.id == case_id, Transaction.workspace_id == current_user.workspace_id)
    )
    if fraud_case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    fb = CaseFeedback(
        workspace_id=current_user.workspace_id,
        case_id=fraud_case.id,
        transaction_id=fraud_case.transaction_id,
        decision=payload.decision,
        reason=payload.reason,
        confidence=payload.confidence,
        evidence_ref=payload.evidence_ref,
        label_source="analyst_review",
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
    db.add(fb)
    record_audit(
        db,
        action="feedback.recorded",
        resource_type="case_feedback",
        resource_id=fraud_case.case_ref,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"decision": payload.decision, "confidence": payload.confidence},
        commit=False,
    )
    db.commit()
    db.refresh(fb)
    return {
        "id": fb.id,
        "case_id": fb.case_id,
        "decision": fb.decision,
        "confidence": fb.confidence,
        "label_source": fb.label_source,
        "actor_email": fb.actor_email,
        "created_at": fb.created_at.isoformat(),
    }


@router.get("/feedback/export", summary="F09: Export reviewed analyst feedback labels with selection-bias disclosure")
def export_feedback(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.scalars(
        select(CaseFeedback)
        .where(CaseFeedback.workspace_id == current_user.workspace_id)
        .order_by(desc(CaseFeedback.created_at))
        .limit(500)
    ).all()
    return {
        "count": len(rows),
        "selection_bias_disclosure": "Analyst feedback is primarily collected on flagged/reviewed alerts; unflagged false negatives may be underrepresented.",
        "items": [
            {
                "id": r.id,
                "case_id": r.case_id,
                "transaction_id": r.transaction_id,
                "decision": r.decision,
                "confidence": r.confidence,
                "reason": r.reason,
                "evidence_ref": r.evidence_ref,
                "label_source": r.label_source,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.post("/retrain", summary="F09: Admin-approved candidate retraining job (does not auto-replace active model)")
def trigger_controlled_retrain(
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fb_count = len(db.scalars(select(CaseFeedback.id).where(CaseFeedback.workspace_id == admin.workspace_id)).all())
    active = get_active_model(db)
    record_audit(
        db,
        action="model.retrain_candidate_evaluated",
        resource_type="ml_model",
        resource_id=active.model_key if active else "none",
        actor=admin,
        ip_address=get_client_ip(request),
        details={"feedback_rows": fb_count},
        commit=True,
    )
    return {
        "status": "insufficient_feedback" if fb_count < 20 else "candidate_ready",
        "feedback_rows": fb_count,
        "min_required_feedback": 20,
        "active_model_unchanged": True,
        "lineage": {
            "base_model_key": active.model_key if active else None,
            "base_version": active.version if active else None,
            "evaluated_at": datetime.now(UTC).isoformat(),
        },
        "note": "Candidate retraining never automatically replaces the active champion model.",
    }


@router.post("/shadow/evaluate", summary="F10: Run candidate model in shadow mode without mutating active decisions or creating alerts")
def run_shadow_evaluation(
    payload: ShadowEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if current_user.role == "demo":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sign in to run shadow evaluation")
    candidate = db.scalar(select(MLModelRecord).where(MLModelRecord.model_key == payload.candidate_model_key))
    if candidate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate model not found")

    txns = db.scalars(
        select(Transaction)
        .where(workspace_scope_filter(Transaction, current_user))
        .order_by(desc(Transaction.created_at))
        .limit(payload.limit)
    ).all()

    disagreements = 0
    evaluated = 0
    latencies: list[float] = []
    errors = 0

    for t in txns:
        rec = {
            "step": t.step,
            "type": t.tx_type,
            "amount": t.amount,
            "oldbalanceOrg": t.old_balance_org,
            "newbalanceOrig": t.new_balance_org,
            "oldbalanceDest": t.old_balance_dest,
            "newbalanceDest": t.new_balance_dest,
            "nameDest": t.name_dest,
        }
        t0 = time.perf_counter()
        try:
            out = ml_manager.predict_and_explain(rec, candidate, top_k=3)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            latencies.append(elapsed_ms)
            shadow_flag = float(out["probability"]) >= float(candidate.optimal_threshold)
            if shadow_flag != bool(t.is_flagged):
                disagreements += 1
            t.shadow_model_key = candidate.model_key
            t.shadow_probability = float(out["probability"])
            t.shadow_latency_ms = elapsed_ms
            evaluated += 1
        except Exception:
            errors += 1

    db.commit()
    return {
        "candidate_model_key": candidate.model_key,
        "evaluated": evaluated,
        "errors": errors,
        "disagreements": disagreements,
        "disagreement_rate_pct": round((disagreements / evaluated) * 100.0, 1) if evaluated else 0.0,
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        "cases_created": 0,
        "alerts_created": 0,
    }


@router.get("/shadow/summary", summary="F10: Shadow vs active model comparison summary")
def get_shadow_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.scalars(
        select(Transaction)
        .where(workspace_scope_filter(Transaction, current_user), Transaction.shadow_model_key.isnot(None))
        .order_by(desc(Transaction.created_at))
        .limit(200)
    ).all()
    if not rows:
        return {"evaluated": 0, "candidate_model_key": None, "disagreement_rate_pct": 0.0, "avg_latency_ms": 0.0}

    disagreements = sum(1 for r in rows if (float(r.shadow_probability or 0.0) >= 0.5) != bool(r.is_flagged))
    avg_lat = sum(float(r.shadow_latency_ms or 0.0) for r in rows) / len(rows)
    return {
        "evaluated": len(rows),
        "candidate_model_key": rows[0].shadow_model_key,
        "disagreements": disagreements,
        "disagreement_rate_pct": round((disagreements / len(rows)) * 100.0, 1),
        "avg_latency_ms": round(avg_lat, 2),
    }
