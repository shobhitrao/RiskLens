"""Reproducible M3 balance-availability experiment on 32,000 synthetic PaySim rows (seed=42).

Compares three evaluation regimes on the strict step-grouped future test split:
1. Post-payment model evaluated on recorded post-balances (`newbalanceOrig`, `newbalanceDest`).
2. Same post-payment model & threshold evaluated with calculated candidate balances (simulating pre-payment).
3. Retrained pre-payment model (using strictly pre-authorization features).

Usage:
    python -m ml.balance_check
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from ml.data_generator import generate_paysim_benchmark
from ml.evaluate import evaluate_predictions
from ml.features import build_feature_frame, build_pre_payment_feature_frame
from ml.train import time_based_split, train_pipeline


def run_balance_experiment(n_rows: int = 32_000, seed: int = 42) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp_dir:
        art_dir = Path(tmp_dir)
        registry = train_pipeline(artifacts_dir=art_dir, n_synthetic=n_rows, seed=seed)

        df = generate_paysim_benchmark(n_rows=n_rows, fraud_rate=0.018, seed=seed)
        _, _, test_df = time_based_split(df)
        y_test = test_df["isFraud"].astype(int).to_numpy()

        # Simulate pre-payment omission of post-balances
        test_no_post = test_df.drop(columns=["newbalanceOrig", "newbalanceDest"])
        x_test_recorded = build_feature_frame(test_df).to_numpy(dtype=np.float64)
        x_test_calculated = build_feature_frame(test_no_post).to_numpy(dtype=np.float64)
        x_test_pre = build_pre_payment_feature_frame(test_no_post).to_numpy(dtype=np.float64)

        results: dict[str, Any] = {
            "n_rows": n_rows,
            "seed": seed,
            "test_rows": len(test_df),
            "test_positives": int(y_test.sum()),
            "test_steps": [int(test_df["step"].min()), int(test_df["step"].max())],
            "models": {},
        }

        for model_key in ("random_forest", "xgboost"):
            post_meta = next(m for m in registry["models"] if m["model_key"] == model_key)
            pre_meta = next(m for m in registry["pre_payment_models"] if m["model_key"] == model_key)
            post_model = joblib.load(art_dir / f"{model_key}.joblib")
            pre_model = joblib.load(art_dir / f"pre_{model_key}.joblib")

            post_thr = float(post_meta["optimal_threshold"])
            pre_thr = float(pre_meta["optimal_threshold"])

            m_rec = evaluate_predictions(y_test, post_model.predict_proba(x_test_recorded)[:, 1], post_thr)
            m_calc = evaluate_predictions(y_test, post_model.predict_proba(x_test_calculated)[:, 1], post_thr)
            m_pre = evaluate_predictions(y_test, pre_model.predict_proba(x_test_pre)[:, 1], pre_thr)

            results["models"][model_key] = {
                "recorded_post_balances": {
                    "tp": m_rec["confusion_matrix"]["tp"],
                    "fp": m_rec["confusion_matrix"]["fp"],
                    "fn": m_rec["confusion_matrix"]["fn"],
                    "precision": m_rec["precision"],
                    "recall": m_rec["recall"],
                    "f1": m_rec["f1_score"],
                    "pr_auc": m_rec["pr_auc"],
                },
                "calculated_balances_with_post_model": {
                    "tp": m_calc["confusion_matrix"]["tp"],
                    "fp": m_calc["confusion_matrix"]["fp"],
                    "fn": m_calc["confusion_matrix"]["fn"],
                    "precision": m_calc["precision"],
                    "recall": m_calc["recall"],
                    "f1": m_calc["f1_score"],
                    "pr_auc": m_calc["pr_auc"],
                },
                "retrained_pre_payment_model": {
                    "tp": m_pre["confusion_matrix"]["tp"],
                    "fp": m_pre["confusion_matrix"]["fp"],
                    "fn": m_pre["confusion_matrix"]["fn"],
                    "precision": m_pre["precision"],
                    "recall": m_pre["recall"],
                    "f1": m_pre["f1_score"],
                    "pr_auc": m_pre["pr_auc"],
                },
            }

        return results


if __name__ == "__main__":
    print(json.dumps(run_balance_experiment(), indent=2))
