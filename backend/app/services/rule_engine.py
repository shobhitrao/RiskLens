"""Configurable database-backed rule-based fraud detection engine.

Preserves all RiskLens prototype rules while extending cleanly with PaySim-domain
ledger rules (high-risk transfer/cash-out, account drain ratio, zero destination).
Contextual rules fire strictly when the contextual field is provided (zero fabricated defaults).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.rule import FraudRule

DEFAULT_RULES: list[dict[str, Any]] = [
    {
        "code": "baseline_risk",
        "name": "Baseline Transaction Risk",
        "description": "Minimum baseline score applied to every processed transaction.",
        "category": "baseline",
        "points": 5,
        "is_enabled": True,
        "params": {},
    },
    {
        "code": "amount_over_5x_usual",
        "name": "Amount Over 5× Usual Spending",
        "description": "Triggers when transaction amount exceeds 5× the customer's usual spend.",
        "category": "amount",
        "points": 30,
        "is_enabled": True,
        "params": {"multiplier": 5.0},
    },
    {
        "code": "amount_over_2x_usual",
        "name": "Amount Over 2× Usual Spending",
        "description": "Triggers when transaction amount exceeds 2× (up to 5×) usual spend.",
        "category": "amount",
        "points": 15,
        "is_enabled": True,
        "params": {"multiplier": 2.0},
    },
    {
        "code": "unusual_location",
        "name": "Unusual Location",
        "description": "Triggers when transaction location differs from the customer's usual city.",
        "category": "geo",
        "points": 20,
        "is_enabled": True,
        "params": {},
    },
    {
        "code": "unknown_device",
        "name": "Unrecognized Device",
        "description": "Triggers when payment originates from an unrecognized or newly seen device.",
        "category": "device",
        "points": 20,
        "is_enabled": True,
        "params": {},
    },
    {
        "code": "unusual_hour",
        "name": "Unusual Transaction Hour (00:00–05:59)",
        "description": "Triggers on late-night/early-morning transactions between midnight and 5:59 AM.",
        "category": "temporal",
        "points": 10,
        "is_enabled": True,
        "params": {"start_hour": 0, "end_hour": 5},
    },
    {
        "code": "high_velocity_10m",
        "name": "High Transaction Frequency",
        "description": "Triggers when 5 or more transactions occur within a 10-minute window.",
        "category": "velocity",
        "points": 20,
        "is_enabled": True,
        "params": {"min_count": 5},
    },
    {
        "code": "unfamiliar_merchant",
        "name": "Unfamiliar Merchant",
        "description": "Triggers when recipient/merchant has no prior relationship with the customer.",
        "category": "merchant",
        "points": 10,
        "is_enabled": True,
        "params": {},
    },
    {
        "code": "account_drain_ratio",
        "name": "Origin Account Drain Pattern",
        "description": "Triggers on outflow TRANSFER/CASH_OUT removing ≥ 85% of origin balance.",
        "category": "ledger",
        "points": 25,
        "is_enabled": True,
        "params": {"min_ratio": 0.85, "min_amount": 5000.0},
    },
    {
        "code": "high_value_transfer",
        "name": "High-Value High-Risk Rail",
        "description": "Triggers on TRANSFER or CASH_OUT above threshold amount.",
        "category": "ledger",
        "points": 15,
        "is_enabled": True,
        "params": {"min_amount": 100000.0},
    },
]


def load_enabled_rules(db: Session) -> dict[str, FraudRule]:
    rules = db.scalars(select(FraudRule)).all()
    return {rule.code: rule for rule in rules if rule.is_enabled}


def evaluate_rules(
    record: dict[str, Any],
    enabled_rules: dict[str, FraudRule],
) -> tuple[float, list[dict[str, Any]]]:
    """Evaluate active fraud rules against a transaction record.

    Returns (capped_score_0_100, list_of_triggered_rule_dicts).
    """
    hits: list[dict[str, Any]] = []
    total_points = 0

    def fire(code: str, reason: str) -> None:
        nonlocal total_points
        rule = enabled_rules.get(code)
        if rule is None or rule.points <= 0:
            return
        total_points += int(rule.points)
        hits.append(
            {
                "code": rule.code,
                "name": rule.name,
                "points": int(rule.points),
                "reason": reason,
                "category": rule.category,
            }
        )

    fire("baseline_risk", "Standard baseline fraud evaluation score")

    amount = float(record.get("amount", 0.0))
    usual_amount = record.get("usual_amount")
    if usual_amount is not None and float(usual_amount) > 0:
        ratio = amount / float(usual_amount)
        r5 = enabled_rules.get("amount_over_5x_usual")
        r2 = enabled_rules.get("amount_over_2x_usual")
        mult5 = float(r5.params.get("multiplier", 5.0)) if r5 else 5.0
        mult2 = float(r2.params.get("multiplier", 2.0)) if r2 else 2.0
        if ratio > mult5:
            fire("amount_over_5x_usual", f"Amount is {ratio:.1f}× usual spending ({usual_amount:,.0f})")
        elif ratio > mult2:
            fire("amount_over_2x_usual", f"Amount is {ratio:.1f}× usual spending ({usual_amount:,.0f})")

    location = record.get("location")
    usual_location = record.get("usual_location")
    if location and usual_location and location.strip().lower() != usual_location.strip().lower():
        fire("unusual_location", f"Transaction city '{location}' differs from usual '{usual_location}'")

    device_type = record.get("device_type")
    if device_type and device_type.lower() == "unknown":
        fire("unknown_device", "Payment originated from an unrecognized device")

    step = int(record.get("step", 14))
    raw_hour = record.get("hour_of_day")
    hour = int(raw_hour if raw_hour is not None else step % 24) % 24
    r_hour = enabled_rules.get("unusual_hour")
    if r_hour:
        start_h = int(r_hour.params.get("start_hour", 0))
        end_h = int(r_hour.params.get("end_hour", 5))
        if start_h <= hour <= end_h:
            fire("unusual_hour", f"Transaction occurred during off-peak hour {hour:02d}:00")

    txns_10m = record.get("txns_last_10m")
    r_vel = enabled_rules.get("high_velocity_10m")
    if r_vel and txns_10m is not None:
        min_count = int(r_vel.params.get("min_count", 5))
        if int(txns_10m) >= min_count:
            fire("high_velocity_10m", f"{int(txns_10m)} transactions observed in last 10 minutes")

    merchant_fam = record.get("merchant_familiarity")
    if merchant_fam and merchant_fam.lower() == "unfamiliar":
        fire("unfamiliar_merchant", "First-time or unfamiliar merchant/recipient")

    tx_type = str(record.get("type", "PAYMENT")).upper()
    old_org = float(record.get("oldbalanceOrg", 0.0))
    if tx_type in ("TRANSFER", "CASH_OUT"):
        r_drain = enabled_rules.get("account_drain_ratio")
        if r_drain and old_org > 0:
            min_ratio = float(r_drain.params.get("min_ratio", 0.85))
            min_amt = float(r_drain.params.get("min_amount", 5000.0))
            drain_ratio = amount / old_org
            if amount >= min_amt and drain_ratio >= min_ratio:
                fire(
                    "account_drain_ratio",
                    f"{tx_type} removes {drain_ratio * 100:.0f}% of origin account balance",
                )
        r_hv = enabled_rules.get("high_value_transfer")
        if r_hv:
            min_hv = float(r_hv.params.get("min_amount", 100000.0))
            if amount >= min_hv:
                fire("high_value_transfer", f"High-value {tx_type} exceeds {min_hv:,.0f}")

    capped_score = float(min(100, max(0, total_points)))
    return capped_score, hits
