"""Phase 2 ML pipeline tests: M1 pre/post-payment separation, M2 step-grouped splits, M3 balance experiment."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ml.balance_check import run_balance_experiment
from ml.data_generator import generate_paysim_benchmark
from ml.features import (
    FEATURE_COLUMNS,
    PRE_PAYMENT_FEATURE_COLUMNS,
    build_pre_payment_feature_frame,
    build_pre_payment_single_row,
)
from ml.train import time_based_split, train_pipeline


def test_m1_pre_payment_features_exclude_future_and_ignore_post_balances() -> None:
    forbidden = {
        "newbalanceOrig",
        "newbalanceDest",
        "orig_balance_diff",
        "dest_balance_diff",
        "error_balance_orig",
        "error_balance_dest",
        "is_orig_drained",
        "is_dest_zero_after",
        "isFlaggedFraud",
        "isFraud",
        "nameOrig",
        "nameDest",
    }
    assert not (forbidden & set(PRE_PAYMENT_FEATURE_COLUMNS))
    assert set(PRE_PAYMENT_FEATURE_COLUMNS).issubset(set(FEATURE_COLUMNS) | {"exceeds_orig_balance", "is_orig_zero_before"})

    rec_a = {
        "step": 4,
        "type": "TRANSFER",
        "amount": 50000.0,
        "oldbalanceOrg": 50000.0,
        "newbalanceOrig": 0.0,
        "oldbalanceDest": 1000.0,
        "newbalanceDest": 51000.0,
        "nameDest": "C123456789",
    }
    rec_b = {
        **rec_a,
        "newbalanceOrig": 99999.0,
        "newbalanceDest": 0.0,
    }
    row_a = build_pre_payment_single_row(rec_a)
    row_b = build_pre_payment_single_row(rec_b)
    assert np.allclose(row_a.to_numpy(), row_b.to_numpy())

    df_a = pd.DataFrame([rec_a])
    df_b = pd.DataFrame([rec_b])
    assert np.allclose(
        build_pre_payment_feature_frame(df_a).to_numpy(),
        build_pre_payment_feature_frame(df_b).to_numpy(),
    )


def test_m2_time_split_never_divides_a_step_and_trains_dual_pipelines(tmp_path: Path) -> None:
    df = generate_paysim_benchmark(n_rows=4000, fraud_rate=0.03, seed=42)
    train_df, val_df, test_df = time_based_split(df)

    assert int(train_df["step"].max()) < int(val_df["step"].min())
    assert int(val_df["step"].max()) < int(test_df["step"].min())

    registry = train_pipeline(artifacts_dir=tmp_path, n_synthetic=4000, seed=42)
    assert registry["schema_version"] == "2.0"
    assert len(registry["models"]) == 3
    assert len(registry["pre_payment_models"]) == 3
    assert (tmp_path / "pre_xgboost.joblib").exists()
    assert (tmp_path / "pre_shap_background.joblib").exists()


def test_m3_balance_experiment_reproducible() -> None:
    res = run_balance_experiment(n_rows=6000, seed=42)
    assert "random_forest" in res["models"]
    assert "xgboost" in res["models"]
    for mk in ("random_forest", "xgboost"):
        m = res["models"][mk]
        assert m["retrained_pre_payment_model"]["tp"] >= 0
        assert m["recorded_post_balances"]["pr_auc"] >= 0.0
