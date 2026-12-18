"""Unit tests for canonical ML feature engineering and configurable rule engine."""

from __future__ import annotations

import pandas as pd
from app.models.rule import FraudRule
from app.services.rule_engine import DEFAULT_RULES, evaluate_rules

from ml.features import FEATURE_COLUMNS, build_feature_frame, build_single_feature_row


def _rule_map() -> dict[str, FraudRule]:
    return {
        d["code"]: FraudRule(
            id=idx + 1,
            code=d["code"],
            name=d["name"],
            description=d["description"],
            category=d["category"],
            points=d["points"],
            is_enabled=d["is_enabled"],
            params=d["params"],
        )
        for idx, d in enumerate(DEFAULT_RULES)
    }


def test_feature_frame_excludes_leakage_columns() -> None:
    df = pd.DataFrame(
        [
            {
                "step": 27,
                "type": "TRANSFER",
                "amount": 50000.0,
                "nameOrig": "C111111111",
                "oldbalanceOrg": 50000.0,
                "newbalanceOrig": 0.0,
                "nameDest": "C222222222",
                "oldbalanceDest": 0.0,
                "newbalanceDest": 0.0,
                "isFraud": 1,
                "isFlaggedFraud": 1,
            }
        ]
    )
    x = build_feature_frame(df)
    assert list(x.columns) == FEATURE_COLUMNS
    assert "isFraud" not in x.columns
    assert "isFlaggedFraud" not in x.columns
    assert "nameOrig" not in x.columns
    assert "nameDest" not in x.columns
    assert x.iloc[0]["hour_of_day"] == 3.0
    assert x.iloc[0]["is_night"] == 1.0
    assert x.iloc[0]["is_orig_drained"] == 1.0
    assert x.iloc[0]["dest_is_merchant"] == 0.0


def test_train_and_inference_feature_parity() -> None:
    record = {
        "step": 14,
        "type": "PAYMENT",
        "amount": 2500.0,
        "oldbalanceOrg": 48000.0,
        "oldbalanceDest": 0.0,
        "nameDest": "M99887766",
    }
    single = build_single_feature_row(record)
    batch = build_feature_frame(pd.DataFrame([record]))
    pd.testing.assert_frame_equal(single, batch)
    assert single.iloc[0]["dest_is_merchant"] == 1.0
    assert single.iloc[0]["type_PAYMENT"] == 1.0


def test_rule_engine_normal_vs_suspicious_prototype_scenarios() -> None:
    rules = _rule_map()
    normal_score, normal_hits = evaluate_rules(
        {
            "amount": 2500,
            "usual_amount": 3000,
            "location": "Delhi",
            "usual_location": "Delhi",
            "device_type": "recognized",
            "hour_of_day": 14,
            "txns_last_10m": 1,
            "merchant_familiarity": "regular",
            "type": "PAYMENT",
            "oldbalanceOrg": 50000,
        },
        rules,
    )
    assert normal_score == 5.0
    assert [h["code"] for h in normal_hits] == ["baseline_risk"]

    suspicious_score, suspicious_hits = evaluate_rules(
        {
            "amount": 85000,
            "usual_amount": 3000,
            "location": "London",
            "usual_location": "Delhi",
            "device_type": "unknown",
            "hour_of_day": 3,
            "txns_last_10m": 8,
            "merchant_familiarity": "unfamiliar",
            "type": "CASH_OUT",
            "oldbalanceOrg": 85000,
        },
        rules,
    )
    assert suspicious_score == 100.0  # capped
    codes = {h["code"] for h in suspicious_hits}
    assert {
        "baseline_risk",
        "amount_over_5x_usual",
        "unusual_location",
        "unknown_device",
        "unusual_hour",
        "high_velocity_10m",
        "unfamiliar_merchant",
        "account_drain_ratio",
    }.issubset(codes)


def test_rule_engine_respects_disabled_rules() -> None:
    rules = _rule_map()
    rules.pop("unknown_device")
    score, hits = evaluate_rules(
        {"amount": 1000, "device_type": "unknown", "hour_of_day": 14, "type": "PAYMENT"},
        rules,
    )
    assert score == 5.0
    assert all(h["code"] != "unknown_device" for h in hits)
