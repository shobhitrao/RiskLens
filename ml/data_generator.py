"""Reproducible PaySim-schema synthetic benchmark dataset generator.

Used ONLY when the official Kaggle PaySim CSV (`data/paysim.csv`) is not supplied.
Models realistic financial behavior (skewed amounts, diurnal hour patterns, class
imbalance ~1.4%, and overlapping legitimate/fraudulent distributions so evaluation
metrics reflect non-trivial generalization rather than trivially separable labels).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TYPES = np.array(["PAYMENT", "CASH_IN", "CASH_OUT", "TRANSFER", "DEBIT"])
TYPE_PROBS = np.array([0.34, 0.22, 0.34, 0.09, 0.01])


def generate_paysim_benchmark(
    n_rows: int = 40_000,
    fraud_rate: float = 0.018,
    seed: int = 42,
    n_steps: int = 744,
) -> pd.DataFrame:
    """Generate a time-ordered PaySim-compatible synthetic dataset."""
    rng = np.random.default_rng(seed)

    # Sort by time step so downstream time-based splits behave like PaySim logs.
    # Slight diurnal cycle for transaction volume.
    step_hours = np.arange(n_steps)
    hour_weights = 0.45 + 0.55 * np.sin((step_hours % 24 - 6) * np.pi / 18.0).clip(min=0.1)
    hour_weights /= hour_weights.sum()
    steps = np.sort(rng.choice(step_hours + 1, size=n_rows, p=hour_weights))

    tx_types = rng.choice(TYPES, size=n_rows, p=TYPE_PROBS)
    is_fraud = np.zeros(n_rows, dtype=np.int64)

    # Allocate fraud labels across TRANSFER and CASH_OUT (matching PaySim domain rules),
    # with mild temporal drift so test-split evaluation is meaningful.
    eligible_idx = np.where(np.isin(tx_types, ["TRANSFER", "CASH_OUT"]))[0]
    target_fraud = max(40, round(n_rows * fraud_rate))
    target_fraud = min(target_fraud, len(eligible_idx) // 3)
    fraud_idx = rng.choice(eligible_idx, size=target_fraud, replace=False)
    is_fraud[fraud_idx] = 1

    amounts = np.zeros(n_rows, dtype=np.float64)
    old_org = np.zeros(n_rows, dtype=np.float64)
    new_org = np.zeros(n_rows, dtype=np.float64)
    old_dest = np.zeros(n_rows, dtype=np.float64)
    new_dest = np.zeros(n_rows, dtype=np.float64)
    name_orig = np.array([f"C{rng.integers(100000000, 999999999)}" for _ in range(n_rows)])
    name_dest = np.empty(n_rows, dtype=object)

    for i in range(n_rows):
        t = tx_types[i]
        hour = int(steps[i] % 24)
        fraud = int(is_fraud[i])

        if t == "PAYMENT":
            name_dest[i] = f"M{rng.integers(100000000, 999999999)}"
            amt = float(np.round(np.exp(rng.normal(7.6, 1.1)), 2))
            bal_o = float(np.round(max(amt * rng.uniform(1.2, 18.0), rng.exponential(25000.0)), 2))
            amounts[i] = amt
            old_org[i] = bal_o
            new_org[i] = round(max(0.0, bal_o - amt), 2)
            old_dest[i] = 0.0
            new_dest[i] = 0.0
        elif t == "CASH_IN":
            name_dest[i] = f"C{rng.integers(100000000, 999999999)}"
            amt = float(np.round(np.exp(rng.normal(9.4, 1.0)), 2))
            bal_o = float(np.round(rng.exponential(35000.0), 2))
            bal_d = float(np.round(rng.exponential(80000.0) + amt, 2))
            amounts[i] = amt
            old_org[i] = bal_o
            new_org[i] = round(bal_o + amt, 2)
            old_dest[i] = bal_d
            new_dest[i] = round(max(0.0, bal_d - amt), 2)
        elif t == "DEBIT":
            name_dest[i] = f"C{rng.integers(100000000, 999999999)}"
            amt = float(np.round(np.exp(rng.normal(7.9, 1.0)), 2))
            bal_o = float(np.round(amt * rng.uniform(1.0, 20.0), 2))
            bal_d = float(np.round(rng.exponential(45000.0), 2))
            amounts[i] = amt
            old_org[i] = bal_o
            new_org[i] = round(max(0.0, bal_o - amt), 2)
            old_dest[i] = bal_d
            new_dest[i] = round(bal_d + amt, 2)
        else:
            # TRANSFER or CASH_OUT
            name_dest[i] = f"C{rng.integers(100000000, 999999999)}"
            if fraud == 1:
                # Realistic mixture: ~65% classic full-drain mule pattern, ~35% partial/stealthy fraud
                stealth = rng.random() < 0.35
                if not stealth:
                    bal_o = float(np.round(np.exp(rng.normal(11.1, 1.05)), 2))
                    amt = float(np.round(bal_o * rng.uniform(0.85, 1.0), 2))
                    new_o = round(max(0.0, bal_o - amt if rng.random() < 0.25 else 0.0), 2)
                    if rng.random() < 0.55:
                        bal_d = 0.0
                        new_d = 0.0 if t == "TRANSFER" and rng.random() < 0.65 else round(amt, 2)
                    else:
                        bal_d = float(np.round(rng.exponential(30000.0), 2))
                        new_d = round(bal_d + amt * rng.uniform(0.0, 1.0), 2)
                else:
                    # Stealthier fraud overlapping legitimate high-value transfers
                    bal_o = float(np.round(np.exp(rng.normal(10.6, 1.15)), 2))
                    amt = float(np.round(bal_o * rng.uniform(0.28, 0.88), 2))
                    new_o = round(max(0.0, bal_o - amt), 2)
                    bal_d = float(np.round(rng.exponential(40000.0), 2))
                    new_d = round(bal_d + amt, 2)
                    # Slightly shift hour to night sometimes
                    if hour in range(6, 23) and rng.random() < 0.35:
                        steps[i] = max(1, (steps[i] // 24) * 24 + int(rng.integers(0, 6)))
                amounts[i] = amt
                old_org[i] = bal_o
                new_org[i] = new_o
                old_dest[i] = bal_d
                new_dest[i] = new_d
            else:
                # Legitimate TRANSFER / CASH_OUT, including hard negatives that drain small/medium balances
                hard_neg = rng.random() < 0.08
                if hard_neg:
                    bal_o = float(np.round(np.exp(rng.normal(10.0, 1.2)), 2))
                    amt = float(np.round(bal_o * rng.uniform(0.7, 1.0), 2))
                    new_o = round(max(0.0, bal_o - amt), 2)
                    bal_d = 0.0 if rng.random() < 0.35 else float(np.round(rng.exponential(50000.0), 2))
                    new_d = round(bal_d + amt, 2)
                else:
                    amt = float(np.round(np.exp(rng.normal(9.3, 1.25)), 2))
                    if rng.random() < 0.25:
                        bal_o = 0.0
                        new_o = 0.0
                    else:
                        bal_o = float(np.round(amt * rng.uniform(1.05, 8.0), 2))
                        new_o = round(max(0.0, bal_o - amt), 2)
                    bal_d = float(np.round(rng.exponential(90000.0), 2))
                    new_d = round(bal_d + amt, 2)
                amounts[i] = amt
                old_org[i] = bal_o
                new_org[i] = new_o
                old_dest[i] = bal_d
                new_dest[i] = new_d

    # Legacy PaySim rule flag (strictly excluded from ML training to prevent leakage!)
    is_flagged = ((tx_types == "TRANSFER") & (amounts > 200_000.0)).astype(np.int64)

    df = pd.DataFrame(
        {
            "step": steps,
            "type": tx_types,
            "amount": amounts,
            "nameOrig": name_orig,
            "oldbalanceOrg": old_org,
            "newbalanceOrig": new_org,
            "nameDest": name_dest,
            "oldbalanceDest": old_dest,
            "newbalanceDest": new_dest,
            "isFraud": is_fraud,
            "isFlaggedFraud": is_flagged,
        }
    )
    return df.sort_values("step", kind="stable").reset_index(drop=True)
