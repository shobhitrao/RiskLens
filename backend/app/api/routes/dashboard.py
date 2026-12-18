"""Dashboard overview and explainability aggregation endpoints."""

from __future__ import annotations

from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.case import FraudCase
from app.models.transaction import Transaction
from app.models.user import User
from app.services.scoring import get_active_model, get_risk_settings
from app.services.serializers import serialize_transaction

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview", summary="Overview KPIs, risk distribution, trend, and recent transactions")
def get_overview(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    total_txns = int(db.scalar(select(func.count(Transaction.id))) or 0)
    flagged_txns = int(db.scalar(select(func.count(Transaction.id)).where(Transaction.is_flagged.is_(True))) or 0)
    low_count = int(db.scalar(select(func.count(Transaction.id)).where(Transaction.risk_level == "low")) or 0)
    med_count = int(db.scalar(select(func.count(Transaction.id)).where(Transaction.risk_level == "medium")) or 0)
    high_count = int(db.scalar(select(func.count(Transaction.id)).where(Transaction.risk_level == "high")) or 0)
    total_volume = float(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0.0))) or 0.0)
    avg_score = float(db.scalar(select(func.coalesce(func.avg(Transaction.combined_score), 0.0))) or 0.0)
    simulated_count = int(db.scalar(select(func.count(Transaction.id)).where(Transaction.is_simulated.is_(True))) or 0)

    open_cases = int(
        db.scalar(select(func.count(FraudCase.id)).where(FraudCase.status.in_(["open", "investigating", "escalated"])))
        or 0
    )
    confirmed_fraud = int(
        db.scalar(select(func.count(FraudCase.id)).where(FraudCase.status == "confirmed_fraud")) or 0
    )
    false_alarms = int(
        db.scalar(select(func.count(FraudCase.id)).where(FraudCase.status == "false_alarm")) or 0
    )

    # Trend grouped by hour bucket across latest 500 transactions
    txns_for_charts = db.scalars(
        select(Transaction).order_by(desc(Transaction.created_at)).limit(500)
    ).all()

    type_buckets: dict[str, dict[str, int | float | str]] = defaultdict(
        lambda: {"type": "", "count": 0, "flagged": 0, "volume": 0.0}
    )
    source_counts: Counter[str] = Counter()
    hour_buckets: dict[int, dict[str, int | float | str]] = defaultdict(
        lambda: {"label": "", "total": 0, "flagged": 0, "avg_score_sum": 0.0}
    )
    rule_counts: Counter[str] = Counter()
    rule_names: dict[str, str] = {}

    for t in txns_for_charts:
        tb = type_buckets[t.tx_type]
        tb["type"] = t.tx_type
        tb["count"] = int(tb["count"]) + 1
        tb["flagged"] = int(tb["flagged"]) + (1 if t.is_flagged else 0)
        tb["volume"] = round(float(tb["volume"]) + t.amount, 2)

        source_counts[t.source] += 1

        hour = t.step % 24
        hb = hour_buckets[hour]
        hb["label"] = f"{hour:02d}:00"
        hb["total"] = int(hb["total"]) + 1
        hb["flagged"] = int(hb["flagged"]) + (1 if t.is_flagged else 0)
        hb["avg_score_sum"] = float(hb["avg_score_sum"]) + t.combined_score

        for r in t.triggered_rules or []:
            code = r.get("code", "unknown")
            rule_counts[code] += 1
            rule_names[code] = r.get("name", code)

    hourly_trend = []
    for h in range(24):
        if h in hour_buckets:
            b = hour_buckets[h]
            total_h = int(b["total"])
            hourly_trend.append(
                {
                    "hour": h,
                    "label": f"{h:02d}:00",
                    "total": total_h,
                    "flagged": int(b["flagged"]),
                    "avg_score": round(float(b["avg_score_sum"]) / max(1, total_h), 1),
                }
            )

    recent_txns = txns_for_charts[:10]
    active_model = get_active_model(db)
    risk_settings = get_risk_settings(db)

    return {
        "kpis": {
            "total_transactions": total_txns,
            "low_risk": low_count,
            "medium_risk": med_count,
            "high_risk": high_count,
            "flagged_count": flagged_txns,
            "flagged_rate": round((flagged_txns / total_txns * 100.0) if total_txns else 0.0, 1),
            "total_volume": round(total_volume, 2),
            "avg_risk_score": round(avg_score, 1),
            "open_cases": open_cases,
            "confirmed_fraud": confirmed_fraud,
            "false_alarms": false_alarms,
            "simulated_count": simulated_count,
        },
        "risk_distribution": [
            {"name": "Low risk", "level": "low", "count": low_count},
            {"name": "Medium risk", "level": "medium", "count": med_count},
            {"name": "High risk", "level": "high", "count": high_count},
        ],
        "volume_by_type": sorted(type_buckets.values(), key=lambda x: int(x["count"]), reverse=True),
        "hourly_trend": hourly_trend,
        "source_breakdown": [{"source": k, "count": v} for k, v in source_counts.items()],
        "top_rules": [
            {"code": code, "name": rule_names[code], "hits": count}
            for code, count in rule_counts.most_common(8)
        ],
        "active_model": {
            "model_key": active_model.model_key,
            "name": active_model.name,
            "dataset_source": active_model.dataset_source,
            "dataset_label": active_model.dataset_label,
            "optimal_threshold": active_model.optimal_threshold,
            "pr_auc": active_model.pr_auc,
            "f1_score": active_model.f1_score,
        }
        if active_model
        else None,
        "thresholds": {
            "medium": risk_settings.medium_risk_threshold,
            "high": risk_settings.high_risk_threshold,
            "ml_weight": risk_settings.ml_weight,
        },
        "recent_transactions": [serialize_transaction(t) for t in recent_txns],
    }


@router.get("/explainability", summary="Global SHAP importance, rule hit frequencies, and sample local explanations")
def get_explainability_summary(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    active_model = get_active_model(db)
    txns = db.scalars(select(Transaction).order_by(desc(Transaction.created_at)).limit(400)).all()

    rule_hits: Counter[str] = Counter()
    rule_points: Counter[str] = Counter()
    rule_names: dict[str, str] = {}
    for t in txns:
        for r in t.triggered_rules or []:
            code = r.get("code", "unknown")
            rule_hits[code] += 1
            rule_points[code] += int(r.get("points", 0))
            rule_names[code] = r.get("name", code)

    global_importance = []
    if active_model and active_model.metadata_json:
        global_importance = active_model.metadata_json.get("global_feature_importance", [])

    flagged_samples = [serialize_transaction(t) for t in txns if t.is_flagged][:12]
    all_samples = [
        {"id": t.id, "txn_ref": t.txn_ref, "combined_score": t.combined_score, "risk_level": t.risk_level, "tx_type": t.tx_type, "amount": t.amount}
        for t in txns[:30]
    ]

    return {
        "active_model": {
            "model_key": active_model.model_key,
            "name": active_model.name,
            "dataset_source": active_model.dataset_source,
            "dataset_label": active_model.dataset_label,
        }
        if active_model
        else None,
        "global_feature_importance": global_importance,
        "rule_frequency": [
            {
                "code": code,
                "name": rule_names[code],
                "hits": count,
                "avg_points": round(rule_points[code] / max(1, count), 1),
            }
            for code, count in rule_hits.most_common(12)
        ],
        "flagged_samples": flagged_samples,
        "selectable_transactions": all_samples,
    }
