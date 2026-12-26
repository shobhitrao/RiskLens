"""Canonical feature engineering shared across training AND real-time inference.

Leakage policy:
- `isFlaggedFraud` (legacy PaySim rule output) is strictly excluded.
- Raw account identifiers (`nameOrig`, `nameDest`) are never used directly; only
  prefix-derived `dest_is_merchant` is extracted.
- All features are deterministic functions of a single transaction record matching
  the PaySim schema (`step`, `type`, `amount`, `oldbalanceOrg`, `newbalanceOrig`,
  `oldbalanceDest`, `newbalanceDest`, `nameDest`).
- When post-transaction balances (`newbalanceOrig`, `newbalanceDest`) are omitted at
  manual inference time, they are computed consistently as candidate ledger balances.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

PAYSIM_TYPES = ("PAYMENT", "TRANSFER", "CASH_OUT", "DEBIT", "CASH_IN")
HIGH_RISK_TYPES = frozenset({"TRANSFER", "CASH_OUT"})

PAYSIM_REQUIRED_COLUMNS = (
    "step",
    "type",
    "amount",
    "oldbalanceOrg",
    "oldbalanceDest",
)

PRE_PAYMENT_FEATURE_COLUMNS: list[str] = [
    "amount",
    "log_amount",
    "hour_of_day",
    "day_index",
    "is_night",
    "oldbalanceOrg",
    "oldbalanceDest",
    "amount_to_orig_ratio",
    "exceeds_orig_balance",
    "is_orig_zero_before",
    "is_dest_zero_before",
    "dest_is_merchant",
    "is_high_risk_type",
    "type_PAYMENT",
    "type_TRANSFER",
    "type_CASH_OUT",
    "type_DEBIT",
    "type_CASH_IN",
]

FEATURE_COLUMNS: list[str] = [
    "amount",
    "log_amount",
    "hour_of_day",
    "day_index",
    "is_night",
    "oldbalanceOrg",
    "newbalanceOrig",
    "oldbalanceDest",
    "newbalanceDest",
    "amount_to_orig_ratio",
    "orig_balance_diff",
    "dest_balance_diff",
    "error_balance_orig",
    "error_balance_dest",
    "is_orig_drained",
    "is_dest_zero_before",
    "is_dest_zero_after",
    "dest_is_merchant",
    "is_high_risk_type",
    "type_PAYMENT",
    "type_TRANSFER",
    "type_CASH_OUT",
    "type_DEBIT",
    "type_CASH_IN",
]

FEATURE_LABELS: dict[str, str] = {
    "amount": "Transaction Amount",
    "log_amount": "Log Transaction Amount",
    "hour_of_day": "Hour of Day (0-23)",
    "day_index": "Day Index",
    "is_night": "Night Hour (00:00-05:59)",
    "oldbalanceOrg": "Origin Balance Before",
    "newbalanceOrig": "Origin Balance After",
    "oldbalanceDest": "Destination Balance Before",
    "newbalanceDest": "Destination Balance After",
    "amount_to_orig_ratio": "Amount / Origin Balance Ratio",
    "exceeds_orig_balance": "Amount Exceeds Origin Balance",
    "is_orig_zero_before": "Origin Zero Balance Before",
    "orig_balance_diff": "Origin Balance Change",
    "dest_balance_diff": "Destination Balance Change",
    "error_balance_orig": "Origin Ledger Discrepancy",
    "error_balance_dest": "Destination Ledger Discrepancy",
    "is_orig_drained": "Origin Account Drained to Zero",
    "is_dest_zero_before": "Destination Zero Balance Before",
    "is_dest_zero_after": "Destination Zero Balance After",
    "dest_is_merchant": "Merchant Destination (M-prefix)",
    "is_high_risk_type": "High-Risk Type (TRANSFER/CASH_OUT)",
    "type_PAYMENT": "Type: PAYMENT",
    "type_TRANSFER": "Type: TRANSFER",
    "type_CASH_OUT": "Type: CASH_OUT",
    "type_DEBIT": "Type: DEBIT",
    "type_CASH_IN": "Type: CASH_IN",
}


def compute_candidate_balances(
    tx_type: str,
    amount: float,
    old_balance_org: float,
    old_balance_dest: float,
    dest_is_merchant: bool,
    new_balance_orig: float | None = None,
    new_balance_dest: float | None = None,
) -> tuple[float, float]:
    """Fill missing post-transaction balances deterministically for inference."""
    normalized_type = tx_type.upper()
    if new_balance_orig is None:
        if normalized_type == "CASH_IN":
            calc_orig = old_balance_org + amount
        else:
            calc_orig = max(0.0, old_balance_org - amount)
    else:
        calc_orig = float(new_balance_orig)

    if new_balance_dest is None:
        if dest_is_merchant:
            # PaySim convention: merchant balances are not disclosed (remain 0).
            calc_dest = 0.0
        elif normalized_type == "CASH_IN":
            calc_dest = max(0.0, old_balance_dest - amount)
        else:
            calc_dest = old_balance_dest + amount
    else:
        calc_dest = float(new_balance_dest)

    return round(calc_orig, 2), round(calc_dest, 2)


def build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Transform a PaySim-schema DataFrame into the exact model feature matrix.

    Safely drops `isFlaggedFraud`, `isFraud`, `nameOrig`, and raw `nameDest`.
    """
    missing = [col for col in PAYSIM_REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required PaySim feature columns: {missing}")

    work = df.copy()
    tx_type = work["type"].astype(str).str.upper().str.strip()
    step = pd.to_numeric(work["step"], errors="coerce").fillna(1).astype(np.int64)
    amount = pd.to_numeric(work["amount"], errors="coerce").fillna(0.0).clip(lower=0.0)
    old_org = pd.to_numeric(work["oldbalanceOrg"], errors="coerce").fillna(0.0).clip(lower=0.0)
    old_dest = pd.to_numeric(work["oldbalanceDest"], errors="coerce").fillna(0.0).clip(lower=0.0)

    if "nameDest" in work.columns:
        dest_is_merchant = work["nameDest"].astype(str).str.upper().str.startswith("M").astype(np.float64)
    else:
        dest_is_merchant = pd.Series(np.zeros(len(work), dtype=np.float64), index=work.index)

    if "newbalanceOrig" in work.columns:
        new_org = pd.to_numeric(work["newbalanceOrig"], errors="coerce")
        fallback_org = np.where(tx_type == "CASH_IN", old_org + amount, np.maximum(0.0, old_org - amount))
        new_org = new_org.fillna(pd.Series(fallback_org, index=work.index)).clip(lower=0.0)
    else:
        new_org = pd.Series(
            np.where(tx_type == "CASH_IN", old_org + amount, np.maximum(0.0, old_org - amount)),
            index=work.index,
            dtype=np.float64,
        )

    if "newbalanceDest" in work.columns:
        new_dest = pd.to_numeric(work["newbalanceDest"], errors="coerce")
        fallback_dest = np.where(
            dest_is_merchant > 0.5,
            0.0,
            np.where(tx_type == "CASH_IN", np.maximum(0.0, old_dest - amount), old_dest + amount),
        )
        new_dest = new_dest.fillna(pd.Series(fallback_dest, index=work.index)).clip(lower=0.0)
    else:
        new_dest = pd.Series(
            np.where(
                dest_is_merchant > 0.5,
                0.0,
                np.where(tx_type == "CASH_IN", np.maximum(0.0, old_dest - amount), old_dest + amount),
            ),
            index=work.index,
            dtype=np.float64,
        )

    hour_of_day = (step % 24).astype(np.float64)
    day_index = (step // 24).astype(np.float64)
    is_night = ((hour_of_day >= 0) & (hour_of_day <= 5)).astype(np.float64)

    orig_diff = old_org - new_org
    dest_diff = new_dest - old_dest
    error_orig = new_org + amount - old_org
    error_dest = old_dest + amount - new_dest
    is_outflow = tx_type != "CASH_IN"
    is_orig_drained = (is_outflow & (old_org > 0.0) & (new_org <= 0.01) & (amount > 0.0)).astype(np.float64)
    is_dest_zero_before = ((old_dest <= 0.01) & (amount > 0.0) & (dest_is_merchant < 0.5)).astype(np.float64)
    is_dest_zero_after = ((new_dest <= 0.01) & (amount > 0.0) & (dest_is_merchant < 0.5)).astype(np.float64)
    is_high_risk_type = tx_type.isin(HIGH_RISK_TYPES).astype(np.float64)

    features = pd.DataFrame(index=work.index)
    features["amount"] = amount.astype(np.float64)
    features["log_amount"] = np.log1p(amount.astype(np.float64))
    features["hour_of_day"] = hour_of_day
    features["day_index"] = day_index
    features["is_night"] = is_night
    features["oldbalanceOrg"] = old_org.astype(np.float64)
    features["newbalanceOrig"] = new_org.astype(np.float64)
    features["oldbalanceDest"] = old_dest.astype(np.float64)
    features["newbalanceDest"] = new_dest.astype(np.float64)
    features["amount_to_orig_ratio"] = (amount / (old_org + 1.0)).clip(upper=1000.0).astype(np.float64)
    features["orig_balance_diff"] = orig_diff.astype(np.float64)
    features["dest_balance_diff"] = dest_diff.astype(np.float64)
    features["error_balance_orig"] = error_orig.astype(np.float64)
    features["error_balance_dest"] = error_dest.astype(np.float64)
    features["is_orig_drained"] = is_orig_drained
    features["is_dest_zero_before"] = is_dest_zero_before
    features["is_dest_zero_after"] = is_dest_zero_after
    features["dest_is_merchant"] = dest_is_merchant
    features["is_high_risk_type"] = is_high_risk_type

    for known_type in PAYSIM_TYPES:
        features[f"type_{known_type}"] = (tx_type == known_type).astype(np.float64)

    return features[FEATURE_COLUMNS].replace([np.inf, -np.inf], 0.0).fillna(0.0)


def has_observed_post_balances(record: dict[str, Any]) -> bool:
    """Return True only when both post-payment ledger balances were explicitly observed."""
    return record.get("newbalanceOrig") is not None and record.get("newbalanceDest") is not None


def build_pre_payment_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Transform a PaySim-schema DataFrame using ONLY inputs available before authorization.

    Strictly excludes `newbalanceOrig`, `newbalanceDest`, `orig_balance_diff`,
    `dest_balance_diff`, `error_balance_orig`, `error_balance_dest`,
    `is_orig_drained`, `is_dest_zero_after`, `isFlaggedFraud`, `isFraud`, and raw IDs.
    """
    missing = [col for col in PAYSIM_REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required PaySim feature columns: {missing}")

    work = df.copy()
    tx_type = work["type"].astype(str).str.upper().str.strip()
    step = pd.to_numeric(work["step"], errors="coerce").fillna(1).astype(np.int64)
    amount = pd.to_numeric(work["amount"], errors="coerce").fillna(0.0).clip(lower=0.0)
    old_org = pd.to_numeric(work["oldbalanceOrg"], errors="coerce").fillna(0.0).clip(lower=0.0)
    old_dest = pd.to_numeric(work["oldbalanceDest"], errors="coerce").fillna(0.0).clip(lower=0.0)

    if "nameDest" in work.columns:
        dest_is_merchant = work["nameDest"].astype(str).str.upper().str.startswith("M").astype(np.float64)
    else:
        dest_is_merchant = pd.Series(np.zeros(len(work), dtype=np.float64), index=work.index)

    hour_of_day = (step % 24).astype(np.float64)
    day_index = (step // 24).astype(np.float64)
    is_night = ((hour_of_day >= 0) & (hour_of_day <= 5)).astype(np.float64)
    is_outflow = tx_type != "CASH_IN"

    features = pd.DataFrame(index=work.index)
    features["amount"] = amount.astype(np.float64)
    features["log_amount"] = np.log1p(amount.astype(np.float64))
    features["hour_of_day"] = hour_of_day
    features["day_index"] = day_index
    features["is_night"] = is_night
    features["oldbalanceOrg"] = old_org.astype(np.float64)
    features["oldbalanceDest"] = old_dest.astype(np.float64)
    features["amount_to_orig_ratio"] = (amount / (old_org + 1.0)).clip(upper=1000.0).astype(np.float64)
    features["exceeds_orig_balance"] = (is_outflow & (amount > old_org + 0.01)).astype(np.float64)
    features["is_orig_zero_before"] = ((old_org <= 0.01) & (amount > 0.0)).astype(np.float64)
    features["is_dest_zero_before"] = ((old_dest <= 0.01) & (amount > 0.0) & (dest_is_merchant < 0.5)).astype(np.float64)
    features["dest_is_merchant"] = dest_is_merchant
    features["is_high_risk_type"] = tx_type.isin(HIGH_RISK_TYPES).astype(np.float64)

    for known_type in PAYSIM_TYPES:
        features[f"type_{known_type}"] = (tx_type == known_type).astype(np.float64)

    return features[PRE_PAYMENT_FEATURE_COLUMNS].replace([np.inf, -np.inf], 0.0).fillna(0.0)


def build_pre_payment_single_row(record: dict[str, Any]) -> pd.DataFrame:
    """Build a 1-row pre-payment feature matrix (ignores any post-payment fields)."""
    row = {
        "step": int(record.get("step", 1)),
        "type": str(record.get("type", "PAYMENT")).upper(),
        "amount": float(record.get("amount", 0.0)),
        "oldbalanceOrg": float(record.get("oldbalanceOrg", 0.0)),
        "oldbalanceDest": float(record.get("oldbalanceDest", 0.0)),
        "nameDest": str(record.get("nameDest", "C000000000")),
    }
    return build_pre_payment_feature_frame(pd.DataFrame([row]))


def build_single_feature_row(record: dict[str, Any]) -> pd.DataFrame:
    """Build a 1-row feature matrix for real-time inference."""
    tx_type = str(record.get("type", "PAYMENT")).upper()
    amount = float(record.get("amount", 0.0))
    old_org = float(record.get("oldbalanceOrg", 0.0))
    old_dest = float(record.get("oldbalanceDest", 0.0))
    name_dest = str(record.get("nameDest", "C000000000"))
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
    row = {
        "step": int(record.get("step", 1)),
        "type": tx_type,
        "amount": amount,
        "oldbalanceOrg": old_org,
        "newbalanceOrig": new_org,
        "oldbalanceDest": old_dest,
        "newbalanceDest": new_dest,
        "nameDest": name_dest,
    }
    return build_feature_frame(pd.DataFrame([row]))
