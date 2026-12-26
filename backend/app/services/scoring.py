"""Hybrid scoring pipeline combining active ML model + DB-configurable rule engine."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import FraudCase
from app.models.ml_model import MLModelRecord
from app.models.settings import RiskSettings
from app.models.transaction import Transaction
from app.models.watchlist import WatchlistEntry
from app.services.feature_bridge import compute_candidate_balances
from app.services.ml_service import ml_manager
from app.services.rule_engine import evaluate_rules, load_enabled_rules


def get_risk_settings(db: Session) -> RiskSettings:
    settings = db.get(RiskSettings, 1)
    if settings is None:
        settings = RiskSettings(id=1)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def get_active_model(db: Session) -> MLModelRecord | None:
    active = db.scalar(select(MLModelRecord).where(MLModelRecord.is_active.is_(True)))
    if active is None:
        active = db.scalar(select(MLModelRecord).where(MLModelRecord.is_champion.is_(True)))
    if active is None:
        active = db.scalar(select(MLModelRecord).limit(1))
    return active


def load_active_watchlist(db: Session, workspace_id: str = "default") -> dict[tuple[str, str], WatchlistEntry]:
    rows = db.scalars(
        select(WatchlistEntry).where(
            WatchlistEntry.is_active.is_(True),
            WatchlistEntry.workspace_id == workspace_id,
        )
    ).all()
    return {(r.entity_type, r.match_value): r for r in rows}


def evaluate_watchlist(
    *,
    name_orig: str,
    name_dest: str,
    merchant_name: str | None,
    location: str | None,
    watchlist_map: dict[tuple[str, str], WatchlistEntry],
) -> tuple[float, bool, list[dict[str, Any]]]:
    if not watchlist_map:
        return 0.0, False, []

    candidates: list[tuple[str, str]] = [
        ("account", name_orig.strip().lower()),
        ("account", name_dest.strip().lower()),
    ]
    if merchant_name and merchant_name.strip():
        candidates.append(("merchant", merchant_name.strip().lower()))
    if location and location.strip():
        candidates.append(("location", location.strip().lower()))

    delta = 0.0
    force_flag = False
    hits: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    for etype, mval in candidates:
        entry = watchlist_map.get((etype, mval))
        if entry is None or entry.id in seen_ids:
            continue
        seen_ids.add(entry.id)
        if entry.list_type == "block":
            delta += 45.0
            force_flag = True
            hits.append(
                {
                    "code": f"watchlist_block_{etype}",
                    "name": f"Watchlist Blocklist ({etype.title()})",
                    "points": 45,
                    "reason": f"Matched blocklisted {etype}: {entry.display_value}"
                    + (f" ({entry.reason})" if entry.reason else ""),
                    "category": "watchlist",
                }
            )
        else:
            delta -= 25.0
            hits.append(
                {
                    "code": f"watchlist_trust_{etype}",
                    "name": f"Trusted Allowlist ({etype.title()})",
                    "points": -25,
                    "reason": f"Matched trusted {etype}: {entry.display_value}"
                    + (f" ({entry.reason})" if entry.reason else ""),
                    "category": "watchlist",
                }
            )

    return delta, force_flag, hits


def evaluate_policy_decision(
    *,
    ml_score: float,
    ml_probability: float,
    rule_score: float,
    optimal_threshold: float,
    medium_risk_threshold: float,
    high_risk_threshold: float,
    ml_weight: float,
    ml_threshold_override: float | None,
    auto_flag_on_ml_threshold: bool,
    has_active_model: bool,
    watchlist_forced_flag: bool = False,
) -> tuple[float, str, bool, float, float]:
    """Pure deterministic policy decision function shared by live scoring, ephemeral scoring, and replay."""
    eff_ml_weight = float(ml_weight) if has_active_model else 0.0
    threshold_used = float(ml_threshold_override) if ml_threshold_override is not None else float(optimal_threshold)
    combined = (eff_ml_weight * float(ml_score)) + ((1.0 - eff_ml_weight) * float(rule_score))
    combined = round(min(100.0, max(0.0, combined)), 2)

    if combined >= float(high_risk_threshold):
        risk_level = "high"
    elif combined >= float(medium_risk_threshold):
        risk_level = "medium"
    else:
        risk_level = "low"

    is_flagged = risk_level == "high"
    if has_active_model and auto_flag_on_ml_threshold and float(ml_probability) >= threshold_used:
        is_flagged = True
        if risk_level == "low":
            risk_level = "medium"

    if watchlist_forced_flag:
        is_flagged = True
        if risk_level == "low":
            risk_level = "medium"

    return combined, risk_level, is_flagged, eff_ml_weight, threshold_used


def compute_hybrid_outcome(
    *,
    ml_score: float,
    ml_probability: float,
    rule_score: float,
    optimal_threshold: float,
    risk_settings: RiskSettings,
    has_active_model: bool,
    watchlist_forced_flag: bool = False,
) -> tuple[float, str, bool, float, float]:
    return evaluate_policy_decision(
        ml_score=ml_score,
        ml_probability=ml_probability,
        rule_score=rule_score,
        optimal_threshold=optimal_threshold,
        medium_risk_threshold=float(risk_settings.medium_risk_threshold),
        high_risk_threshold=float(risk_settings.high_risk_threshold),
        ml_weight=float(risk_settings.ml_weight),
        ml_threshold_override=risk_settings.ml_threshold_override,
        auto_flag_on_ml_threshold=bool(risk_settings.auto_flag_on_ml_threshold),
        has_active_model=has_active_model,
        watchlist_forced_flag=watchlist_forced_flag,
    )


def _new_ref(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def score_and_persist_transaction(
    db: Session,
    record: dict[str, Any],
    *,
    source: str,
    is_simulated: bool,
    workspace_id: str = "default",
    visibility: str = "private",
    event_time: datetime | None = None,
    created_by_id: int | None = None,
    batch_job_id: int | None = None,
    actual_label: int | None = None,
    commit: bool = True,
    precomputed_ml: dict[str, Any] | None = None,
    cached_rules: dict[str, Any] | None = None,
    cached_settings: RiskSettings | None = None,
    cached_model: MLModelRecord | None = None,
    cached_watchlist: dict[tuple[str, str], WatchlistEntry] | None = None,
) -> Transaction:
    risk_settings = cached_settings or get_risk_settings(db)
    enabled_rules = cached_rules if cached_rules is not None else load_enabled_rules(db)
    active_model = cached_model if cached_model is not None else get_active_model(db)
    watchlist_map = cached_watchlist if cached_watchlist is not None else load_active_watchlist(db, workspace_id=workspace_id)

    tx_type = str(record.get("type") or "PAYMENT").upper()
    raw_amount = record.get("amount")
    amount = float(raw_amount if raw_amount is not None else 0.0)
    raw_old_org = record.get("oldbalanceOrg")
    old_org = float(raw_old_org if raw_old_org is not None else 0.0)
    raw_old_dest = record.get("oldbalanceDest")
    old_dest = float(raw_old_dest if raw_old_dest is not None else 0.0)
    name_orig = str(record.get("nameOrig") or f"C{uuid.uuid4().int % 900000000 + 100000000}")
    name_dest = str(record.get("nameDest") or f"C{uuid.uuid4().int % 900000000 + 100000000}")
    dest_is_merchant = name_dest.upper().startswith("M")

    new_org, new_dest = compute_candidate_balances(
        tx_type=tx_type,
        amount=amount,
        old_balance_org=old_org,
        old_balance_dest=old_dest,
        dest_is_merchant=dest_is_merchant,
        new_balance_orig=record.get("newbalanceOrig"),
        new_balance_dest=record.get("newbalanceDest"),
    )

    raw_step = record.get("step")
    step = int(raw_step if raw_step is not None else 14)
    if record.get("hour_of_day") is not None:
        hour = int(record["hour_of_day"]) % 24
        step = (step // 24) * 24 + hour

    normalized = {
        **record,
        "step": step,
        "type": tx_type,
        "amount": amount,
        "oldbalanceOrg": old_org,
        "newbalanceOrig": new_org,
        "oldbalanceDest": old_dest,
        "newbalanceDest": new_dest,
        "nameOrig": name_orig,
        "nameDest": name_dest,
    }

    rule_score, triggered_rules = evaluate_rules(normalized, enabled_rules)
    watchlist_delta, watchlist_flag, watchlist_hits = evaluate_watchlist(
        name_orig=name_orig,
        name_dest=name_dest,
        merchant_name=record.get("merchant_name"),
        location=record.get("location"),
        watchlist_map=watchlist_map,
    )
    if watchlist_hits:
        rule_score = min(100.0, max(0.0, rule_score + watchlist_delta))
        triggered_rules = [*watchlist_hits, *triggered_rules]

    ml_result = (
        precomputed_ml
        if precomputed_ml is not None
        else ml_manager.predict_and_explain(normalized, active_model)
    )

    has_model = active_model is not None and ml_result["model_key"] != "unavailable"
    scoring_mode = str(ml_result.get("scoring_mode") or ("post_payment" if has_model else "rules_only"))
    combined_score, risk_level, is_flagged, ml_weight_used, threshold_used = compute_hybrid_outcome(
        ml_score=float(ml_result["ml_score"]),
        ml_probability=float(ml_result["probability"]),
        rule_score=rule_score,
        optimal_threshold=float(ml_result["optimal_threshold"]),
        risk_settings=risk_settings,
        has_active_model=has_model,
        watchlist_forced_flag=watchlist_flag,
    )

    snapshot = {
        "schema_version": "1.0",
        "model_key": str(ml_result["model_key"]),
        "model_version": active_model.version if active_model else None,
        "scoring_mode": scoring_mode,
        "has_active_model": has_model,
        "ml_probability": float(ml_result["probability"]),
        "ml_score": float(ml_result["ml_score"]),
        "rule_score": round(rule_score, 2),
        "watchlist_delta": round(watchlist_delta, 2),
        "watchlist_forced_flag": bool(watchlist_flag),
        "optimal_threshold": float(ml_result["optimal_threshold"]),
        "ml_threshold_override": risk_settings.ml_threshold_override,
        "auto_flag_on_ml_threshold": bool(risk_settings.auto_flag_on_ml_threshold),
        "medium_risk_threshold": float(risk_settings.medium_risk_threshold),
        "high_risk_threshold": float(risk_settings.high_risk_threshold),
        "ml_weight": float(risk_settings.ml_weight),
        "ml_weight_used": round(ml_weight_used, 3),
        "threshold_used": round(threshold_used, 3),
        "combined_score": combined_score,
        "risk_level": risk_level,
        "is_flagged": is_flagged,
    }

    txn = Transaction(
        txn_ref=record.get("txn_ref") or _new_ref("TXN"),
        source=source,
        is_simulated=is_simulated,
        workspace_id=workspace_id,
        visibility=visibility,
        event_time=event_time or datetime.now(UTC),
        batch_job_id=batch_job_id,
        step=step,
        tx_type=tx_type,
        amount=round(amount, 2),
        name_orig=name_orig,
        old_balance_org=round(old_org, 2),
        new_balance_org=round(new_org, 2),
        name_dest=name_dest,
        old_balance_dest=round(old_dest, 2),
        new_balance_dest=round(new_dest, 2),
        currency=str(record.get("currency", "INR"))[:8],
        usual_amount=float(record["usual_amount"]) if record.get("usual_amount") is not None else None,
        location=record.get("location"),
        usual_location=record.get("usual_location"),
        device_type=record.get("device_type"),
        txns_last_10m=int(record["txns_last_10m"]) if record.get("txns_last_10m") is not None else None,
        merchant_familiarity=record.get("merchant_familiarity"),
        merchant_name=record.get("merchant_name"),
        device_id=record.get("device_id"),
        latitude=float(record["latitude"]) if record.get("latitude") is not None else None,
        longitude=float(record["longitude"]) if record.get("longitude") is not None else None,
        location_quality=record.get("location_quality"),
        idempotency_key=record.get("idempotency_key"),
        actual_label=actual_label,
        ml_model_key=str(ml_result["model_key"]),
        ml_model_version=active_model.version if active_model else None,
        scoring_mode=scoring_mode,
        ml_probability=float(ml_result["probability"]),
        ml_score=float(ml_result["ml_score"]),
        rule_score=round(rule_score, 2),
        combined_score=combined_score,
        risk_level=risk_level,
        is_flagged=is_flagged,
        ml_weight_used=round(ml_weight_used, 3),
        threshold_used=round(threshold_used, 3),
        triggered_rules=triggered_rules,
        shap_explanation=ml_result["shap_explanation"],
        shap_base_value=ml_result["shap_base_value"],
        decision_snapshot=snapshot,
        created_by_id=created_by_id,
    )
    db.add(txn)
    db.flush()

    if is_flagged and risk_settings.auto_create_case_for_high:
        existing_case = db.scalar(select(FraudCase).where(FraudCase.transaction_id == txn.id))
        if existing_case is None:
            priority = "critical" if combined_score >= 85 else ("high" if risk_level == "high" else "medium")
            fraud_case = FraudCase(
                case_ref=_new_ref("CASE"),
                transaction_id=txn.id,
                status="open",
                priority=priority,
            )
            db.add(fraud_case)
            db.flush()

    if commit:
        db.commit()
        db.refresh(txn)
    return txn


def score_transaction_ephemeral(
    db: Session,
    record: dict[str, Any],
    *,
    source: str,
    is_simulated: bool,
    actual_label: int | None = None,
    precomputed_ml: dict[str, Any] | None = None,
    cached_rules: dict[str, Any] | None = None,
    cached_settings: RiskSettings | None = None,
    cached_model: MLModelRecord | None = None,
    cached_watchlist: dict[tuple[str, str], WatchlistEntry] | None = None,
) -> dict[str, Any]:
    """Run full ML + SHAP + Rule Engine scoring in-memory without persisting to the shared database."""
    risk_settings = cached_settings or get_risk_settings(db)
    enabled_rules = cached_rules if cached_rules is not None else load_enabled_rules(db)
    active_model = cached_model if cached_model is not None else get_active_model(db)
    watchlist_map = cached_watchlist if cached_watchlist is not None else load_active_watchlist(db)

    tx_type = str(record.get("type") or "PAYMENT").upper()
    raw_amount = record.get("amount")
    amount = float(raw_amount if raw_amount is not None else 0.0)
    raw_old_org = record.get("oldbalanceOrg")
    old_org = float(raw_old_org if raw_old_org is not None else 0.0)
    raw_old_dest = record.get("oldbalanceDest")
    old_dest = float(raw_old_dest if raw_old_dest is not None else 0.0)
    name_orig = str(record.get("nameOrig") or f"C{uuid.uuid4().int % 900000000 + 100000000}")
    name_dest = str(record.get("nameDest") or f"C{uuid.uuid4().int % 900000000 + 100000000}")
    dest_is_merchant = name_dest.upper().startswith("M")

    new_org, new_dest = compute_candidate_balances(
        tx_type=tx_type,
        amount=amount,
        old_balance_org=old_org,
        old_balance_dest=old_dest,
        dest_is_merchant=dest_is_merchant,
        new_balance_orig=record.get("newbalanceOrig"),
        new_balance_dest=record.get("newbalanceDest"),
    )

    raw_step = record.get("step")
    step = int(raw_step if raw_step is not None else 14)
    if record.get("hour_of_day") is not None:
        hour = int(record["hour_of_day"]) % 24
        step = (step // 24) * 24 + hour

    normalized = {
        **record,
        "step": step,
        "type": tx_type,
        "amount": amount,
        "oldbalanceOrg": old_org,
        "newbalanceOrig": new_org,
        "oldbalanceDest": old_dest,
        "newbalanceDest": new_dest,
        "nameOrig": name_orig,
        "nameDest": name_dest,
    }

    rule_score, triggered_rules = evaluate_rules(normalized, enabled_rules)
    watchlist_delta, watchlist_flag, watchlist_hits = evaluate_watchlist(
        name_orig=name_orig,
        name_dest=name_dest,
        merchant_name=record.get("merchant_name"),
        location=record.get("location"),
        watchlist_map=watchlist_map,
    )
    if watchlist_hits:
        rule_score = min(100.0, max(0.0, rule_score + watchlist_delta))
        triggered_rules = [*watchlist_hits, *triggered_rules]

    ml_result = (
        precomputed_ml
        if precomputed_ml is not None
        else ml_manager.predict_and_explain(normalized, active_model)
    )

    has_model = active_model is not None and ml_result["model_key"] != "unavailable"
    combined_score, risk_level, is_flagged, ml_weight_used, threshold_used = compute_hybrid_outcome(
        ml_score=float(ml_result["ml_score"]),
        ml_probability=float(ml_result["probability"]),
        rule_score=rule_score,
        optimal_threshold=float(ml_result["optimal_threshold"]),
        risk_settings=risk_settings,
        has_active_model=has_model,
        watchlist_forced_flag=watchlist_flag,
    )

    case_mini = None
    if is_flagged and risk_settings.auto_create_case_for_high:
        priority = "critical" if combined_score >= 85 else ("high" if risk_level == "high" else "medium")
        case_mini = {
            "id": 0,
            "case_ref": _new_ref("DEMO-CASE"),
            "status": "open",
            "priority": priority,
            "assigned_to_id": None,
        }

    return {
        "id": 0,
        "txn_ref": record.get("txn_ref") or _new_ref("DEMO-TXN"),
        "source": source,
        "is_simulated": is_simulated,
        "batch_job_id": None,
        "step": step,
        "tx_type": tx_type,
        "amount": round(amount, 2),
        "name_orig": name_orig,
        "old_balance_org": round(old_org, 2),
        "new_balance_org": round(new_org, 2),
        "name_dest": name_dest,
        "old_balance_dest": round(old_dest, 2),
        "new_balance_dest": round(new_dest, 2),
        "currency": str(record.get("currency", "INR"))[:8],
        "usual_amount": float(record["usual_amount"]) if record.get("usual_amount") is not None else None,
        "location": record.get("location"),
        "usual_location": record.get("usual_location"),
        "device_type": record.get("device_type"),
        "txns_last_10m": int(record["txns_last_10m"]) if record.get("txns_last_10m") is not None else None,
        "merchant_familiarity": record.get("merchant_familiarity"),
        "merchant_name": record.get("merchant_name"),
        "actual_label": actual_label,
        "ml_model_key": str(ml_result["model_key"]),
        "ml_probability": float(ml_result["probability"]),
        "ml_score": float(ml_result["ml_score"]),
        "rule_score": round(rule_score, 2),
        "combined_score": combined_score,
        "risk_level": risk_level,
        "is_flagged": is_flagged,
        "ml_weight_used": round(ml_weight_used, 3),
        "threshold_used": round(threshold_used, 3),
        "triggered_rules": triggered_rules,
        "shap_explanation": ml_result["shap_explanation"],
        "shap_base_value": ml_result["shap_base_value"],
        "created_at": datetime.now(UTC).isoformat(),
        "fraud_case": case_mini,
    }
