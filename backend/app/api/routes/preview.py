"""Public read-only preview endpoints serving synthetic/simulated demo data without exposing real user records."""

from __future__ import annotations

from collections import Counter, defaultdict

from fastapi import APIRouter, Depends, Request
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.models.case import FraudCase
from app.models.ml_model import MLModelRecord
from app.models.rule import FraudRule
from app.models.transaction import Transaction
from app.schemas.platform import FraudRuleResponse, MLModelResponse
from app.services.intelligence import build_entity_network
from app.services.scoring import get_active_model, get_risk_settings
from app.services.serializers import serialize_case, serialize_transaction

router = APIRouter(prefix="/preview", tags=["Guest Preview"])


@router.get("/bundle", summary="Read-only synthetic preview bundle for unauthenticated guest visitors")
def get_preview_bundle(request: Request, db: Session = Depends(get_db)) -> dict:
    enforce_rate_limit(request, scope="guest_preview", max_requests=60)

    # Strictly filter to curated public_preview records only (never expose private user records)
    sim_filter = Transaction.visibility == "public_preview"

    total_txns = int(db.scalar(select(func.count(Transaction.id)).where(sim_filter)) or 0)
    flagged_txns = int(
        db.scalar(select(func.count(Transaction.id)).where(sim_filter, Transaction.is_flagged.is_(True))) or 0
    )
    low_count = int(
        db.scalar(select(func.count(Transaction.id)).where(sim_filter, Transaction.risk_level == "low")) or 0
    )
    med_count = int(
        db.scalar(select(func.count(Transaction.id)).where(sim_filter, Transaction.risk_level == "medium")) or 0
    )
    high_count = int(
        db.scalar(select(func.count(Transaction.id)).where(sim_filter, Transaction.risk_level == "high")) or 0
    )
    total_volume = float(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0.0)).where(sim_filter)) or 0.0)
    flagged_volume = float(
        db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0.0)).where(
                sim_filter, Transaction.is_flagged.is_(True)
            )
        )
        or 0.0
    )
    avg_score = float(
        db.scalar(select(func.coalesce(func.avg(Transaction.combined_score), 0.0)).where(sim_filter)) or 0.0
    )

    txns = (
        db.scalars(
            select(Transaction)
            .options(joinedload(Transaction.fraud_case))
            .where(sim_filter)
            .order_by(desc(Transaction.created_at), desc(Transaction.id))
            .limit(50)
        )
        .unique()
        .all()
    )

    cases = (
        db.scalars(
            select(FraudCase)
            .join(FraudCase.transaction)
            .options(
                joinedload(FraudCase.transaction).joinedload(Transaction.fraud_case),
            )
            .where(Transaction.visibility == "public_preview")
            .order_by(desc(FraudCase.created_at), desc(FraudCase.id))
            .limit(30)
        )
        .unique()
        .all()
    )

    # Mask any real user assignment/author names in preview responses
    serialized_cases = []
    for c in cases:
        sc = serialize_case(c)
        if sc.get("assigned_to_name"):
            sc["assigned_to_name"] = "Demo Analyst"
        sc["notes"] = []
        serialized_cases.append(sc)

    type_buckets: dict[str, dict[str, int | float | str]] = defaultdict(
        lambda: {"type": "", "count": 0, "flagged": 0, "volume": 0.0}
    )
    source_counts: Counter[str] = Counter()
    hour_buckets: dict[int, dict[str, int | float | str]] = defaultdict(
        lambda: {"label": "", "total": 0, "flagged": 0, "avg_score_sum": 0.0}
    )
    rule_counts: Counter[str] = Counter()
    rule_points: Counter[str] = Counter()
    rule_names: dict[str, str] = {}

    for t in txns:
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
            rule_points[code] += int(r.get("points", 0))
            rule_names[code] = r.get("name", code)

    hourly_trend = [
        {
            "hour": h,
            "label": f"{h:02d}:00",
            "total": int(hour_buckets[h]["total"]),
            "flagged": int(hour_buckets[h]["flagged"]),
            "avg_score": round(float(hour_buckets[h]["avg_score_sum"]) / max(1, int(hour_buckets[h]["total"])), 1),
        }
        for h in range(24)
        if h in hour_buckets
    ]

    active_model = get_active_model(db)
    risk_settings = get_risk_settings(db)
    models = db.scalars(select(MLModelRecord).order_by(desc(MLModelRecord.is_active), desc(MLModelRecord.pr_auc))).all()
    rules = db.scalars(select(FraudRule).order_by(FraudRule.id.asc())).all()

    open_cases = sum(1 for c in cases if c.status in ("open", "investigating", "escalated"))
    confirmed_fraud = sum(1 for c in cases if c.status == "confirmed_fraud")
    false_alarms = sum(1 for c in cases if c.status == "false_alarm")

    serialized_txns = [serialize_transaction(t) for t in txns]

    # Telemetry histogram from simulated transactions
    buckets = [{"range": f"{i * 10}–{i * 10 + 10}", "total": 0, "flagged": 0} for i in range(10)]
    model_stats: dict[str, dict[str, float | int]] = {}
    for t in txns:
        idx = min(9, max(0, int(float(t.combined_score) // 10)))
        buckets[idx]["total"] += 1
        if t.is_flagged:
            buckets[idx]["flagged"] += 1
        ms = model_stats.setdefault(t.ml_model_key, {"count": 0, "flagged": 0, "score_sum": 0.0})
        ms["count"] = int(ms["count"]) + 1
        ms["flagged"] = int(ms["flagged"]) + (1 if t.is_flagged else 0)
        ms["score_sum"] = float(ms["score_sum"]) + float(t.combined_score)

    active_model_dict = (
        {
            "model_key": active_model.model_key,
            "name": active_model.name,
            "dataset_source": active_model.dataset_source,
            "dataset_label": active_model.dataset_label,
            "optimal_threshold": active_model.optimal_threshold,
            "pr_auc": active_model.pr_auc,
            "f1_score": active_model.f1_score,
        }
        if active_model
        else None
    )

    risk_vol = {"low": 0.0, "medium": 0.0, "high": 0.0}
    for t in txns:
        if t.risk_level in risk_vol:
            risk_vol[t.risk_level] += float(t.amount)

    case_status_counts: Counter[str] = Counter(c.status for c in cases)

    return {
        "overview": {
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
                "simulated_count": total_txns,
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
            "active_model": active_model_dict,
            "thresholds": {
                "medium": risk_settings.medium_risk_threshold,
                "high": risk_settings.high_risk_threshold,
                "ml_weight": risk_settings.ml_weight,
            },
            "recent_transactions": serialized_txns[:10],
        },
        "transactions": serialized_txns,
        "cases": serialized_cases,
        "explainability": {
            "active_model": active_model_dict,
            "global_feature_importance": (active_model.metadata_json or {}).get("global_feature_importance", [])
            if active_model
            else [],
            "rule_frequency": [
                {
                    "code": code,
                    "name": rule_names[code],
                    "hits": count,
                    "avg_points": round(rule_points[code] / max(1, count), 1),
                }
                for code, count in rule_counts.most_common(12)
            ],
            "flagged_samples": [t for t in serialized_txns if t["is_flagged"]][:12],
            "selectable_transactions": [
                {
                    "id": t["id"],
                    "txn_ref": t["txn_ref"],
                    "combined_score": t["combined_score"],
                    "risk_level": t["risk_level"],
                    "tx_type": t["tx_type"],
                    "amount": t["amount"],
                }
                for t in serialized_txns[:30]
            ],
        },
        "models": [MLModelResponse.model_validate(m).model_dump(mode="json") for m in models],
        "telemetry": {
            "total_scored": len(txns),
            "adjudicated_total": confirmed_fraud + false_alarms,
            "confirmed_fraud": confirmed_fraud,
            "false_alarm": false_alarms,
            "analyst_precision_pct": round((confirmed_fraud / (confirmed_fraud + false_alarms)) * 100.0, 1)
            if (confirmed_fraud + false_alarms)
            else None,
            "false_alarm_rate_pct": round((false_alarms / (confirmed_fraud + false_alarms)) * 100.0, 1)
            if (confirmed_fraud + false_alarms)
            else None,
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
        },
        "reports": {
            "total_transactions": total_txns,
            "flagged_transactions": flagged_txns,
            "flagged_rate": round((flagged_txns / total_txns * 100.0) if total_txns else 0.0, 2),
            "total_volume": round(total_volume, 2),
            "flagged_volume": round(flagged_volume, 2),
            "by_source": [{"source": src, "count": cnt} for src, cnt in source_counts.items()],
            "by_risk": [
                {
                    "risk_level": "low",
                    "count": low_count,
                    "volume": round(risk_vol["low"], 2),
                },
                {
                    "risk_level": "medium",
                    "count": med_count,
                    "volume": round(risk_vol["medium"], 2),
                },
                {
                    "risk_level": "high",
                    "count": high_count,
                    "volume": round(risk_vol["high"], 2),
                },
            ],
            "by_type": [
                {"type": k, "count": int(v["count"])}
                for k, v in sorted(type_buckets.items(), key=lambda x: int(x[1]["count"]), reverse=True)
            ],
            "case_status": [{"status": st, "count": cnt} for st, cnt in case_status_counts.items()],
        },
        "rules": [FraudRuleResponse.model_validate(r).model_dump(mode="json") for r in rules],
    }


@router.get("/network/{account_id}", summary="Public read-only entity network for curated preview transactions")
def get_preview_network(account_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    enforce_rate_limit(request, scope="guest_preview_network", max_requests=60)
    return build_entity_network(
        db,
        seed_account=account_id,
        workspace_id="default",
        visibility_filter="public_preview",
        max_hops=2,
    )
