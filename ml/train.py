"""Reproducible end-to-end training pipeline for RiskLens.

Features:
- Accepts real PaySim CSV (`--data data/paysim.csv`) OR generates a PaySim-schema
  synthetic benchmark dataset when absent (clearly flagged in `dataset_source`).
- Strictly excludes leakage columns (`isFlaggedFraud`, `nameOrig`, raw `nameDest`).
- Uses time-based train / validation / test split ordered by `step` (70% / 15% / 15%).
- Compares Logistic Regression, Random Forest, and XGBoost with imbalance handling.
- Tunes fraud probability threshold strictly on the validation split (max F1).
- Evaluates once on the held-out future test split (Precision, Recall, F1, PR-AUC,
  ROC-AUC, Confusion Matrix, ROC/PR curves).
- Computes real global SHAP feature importance and saves explainer-ready artifacts.

Usage:
    python -m ml.train
    python -m ml.train --data data/paysim.csv --max-rows 250000
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml.data_generator import generate_paysim_benchmark
from ml.evaluate import evaluate_predictions, find_optimal_threshold
from ml.features import (
    FEATURE_COLUMNS,
    FEATURE_LABELS,
    PRE_PAYMENT_FEATURE_COLUMNS,
    build_feature_frame,
    build_pre_payment_feature_frame,
)

DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"


def load_dataset(data_path: Path | None, max_rows: int | None, n_synthetic: int, seed: int) -> tuple[pd.DataFrame, str, str]:
    """Load real PaySim CSV if provided and present; otherwise generate synthetic PaySim-schema benchmark."""
    if data_path is not None and data_path.exists():
        df = pd.read_csv(data_path)
        required = {"step", "type", "amount", "oldbalanceOrg", "oldbalanceDest", "isFraud"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"PaySim CSV at {data_path} is missing required columns: {sorted(missing)}")
        df = df.sort_values("step", kind="stable").reset_index(drop=True)
        if max_rows is not None and len(df) > max_rows:
            # Preserve chronological window while ensuring sufficient fraud prevalence if sampling head
            fraud_count_head = int(df.iloc[:max_rows]["isFraud"].sum())
            if fraud_count_head >= 50:
                df = df.iloc[:max_rows].copy().reset_index(drop=True)
            else:
                df = df.iloc[-max_rows:].copy().reset_index(drop=True)
        return df, "paysim_csv", f"Public PaySim CSV ({data_path.name})"

    df = generate_paysim_benchmark(n_rows=n_synthetic, fraud_rate=0.018, seed=seed)
    return (
        df,
        "synthetic_paysim_schema",
        "PaySim-schema synthetic benchmark (replace with Kaggle data/paysim.csv via --data)",
    )


def time_based_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Strict chronological split grouped by complete `step` values (~70% train / ~15% val / ~15% test).

    Never divides a single time step across splits.
    """
    df_sorted = df.sort_values("step", kind="stable").reset_index(drop=True)
    unique_steps = np.sort(df_sorted["step"].unique())
    if len(unique_steps) < 3:
        raise ValueError("Need at least 3 distinct time steps for train/val/test split")

    step_counts = df_sorted.groupby("step", sort=True).size()
    cum_counts = step_counts.cumsum()
    total = len(df_sorted)

    train_cut_idx = int(np.searchsorted(cum_counts.to_numpy(), total * 0.70, side="right"))
    train_cut_idx = max(0, min(train_cut_idx, len(unique_steps) - 3))
    val_cut_idx = int(np.searchsorted(cum_counts.to_numpy(), total * 0.85, side="right"))
    val_cut_idx = max(train_cut_idx + 1, min(val_cut_idx, len(unique_steps) - 2))

    train_max_step = int(unique_steps[train_cut_idx])
    val_max_step = int(unique_steps[val_cut_idx])

    train_df = df_sorted[df_sorted["step"] <= train_max_step].copy()
    val_df = df_sorted[(df_sorted["step"] > train_max_step) & (df_sorted["step"] <= val_max_step)].copy()
    test_df = df_sorted[df_sorted["step"] > val_max_step].copy()

    assert int(train_df["step"].max()) < int(val_df["step"].min()), "Train/val step overlap detected"
    assert int(val_df["step"].max()) < int(test_df["step"].min()), "Val/test step overlap detected"
    return train_df, val_df, test_df


def compute_global_shap_importance(
    model_key: str,
    fitted_model: Any,
    x_sample: pd.DataFrame,
    x_background: pd.DataFrame,
    feature_columns: list[str] = FEATURE_COLUMNS,
) -> list[dict[str, Any]]:
    """Compute real mean(|SHAP|) global feature importances for a trained model."""
    sample_vals = x_sample.values
    bg_vals = x_background.values

    if model_key == "logistic_regression":
        scaler = fitted_model.named_steps["scaler"]
        clf = fitted_model.named_steps["clf"]
        explainer = shap.LinearExplainer(clf, scaler.transform(bg_vals))
        shap_vals = explainer.shap_values(scaler.transform(sample_vals))
    else:
        explainer = shap.TreeExplainer(fitted_model)
        shap_vals = explainer.shap_values(sample_vals)

    # Normalize shape for binary classifiers across shap versions
    if isinstance(shap_vals, list):
        shap_matrix = np.asarray(shap_vals[1], dtype=np.float64)
    else:
        arr = np.asarray(shap_vals, dtype=np.float64)
        shap_matrix = arr[:, :, 1] if arr.ndim == 3 else arr

    mean_abs = np.mean(np.abs(shap_matrix), axis=0)
    total = float(np.sum(mean_abs)) or 1.0

    rows = []
    for col, val in zip(feature_columns, mean_abs):
        rows.append(
            {
                "feature": col,
                "label": FEATURE_LABELS.get(col, col),
                "mean_abs_shap": round(float(val), 5),
                "importance_pct": round(float(val / total * 100.0), 2),
            }
        )
    rows.sort(key=lambda r: r["mean_abs_shap"], reverse=True)
    return rows


def train_pipeline(
    data_path: Path | None = None,
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
    max_rows: int | None = 250_000,
    n_synthetic: int = 32_000,
    seed: int = 42,
) -> dict[str, Any]:
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    df, dataset_source, dataset_label = load_dataset(data_path, max_rows, n_synthetic, seed)

    train_df, val_df, test_df = time_based_split(df)

    x_train = build_feature_frame(train_df)
    y_train = train_df["isFraud"].astype(int).to_numpy()
    x_val = build_feature_frame(val_df)
    y_val = val_df["isFraud"].astype(int).to_numpy()
    x_test = build_feature_frame(test_df)
    y_test = test_df["isFraud"].astype(int).to_numpy()

    neg = int(np.sum(y_train == 0))
    pos = max(1, int(np.sum(y_train == 1)))
    scale_pos_weight = float(neg / pos)

    candidates: dict[str, tuple[str, str, Any]] = {
        "logistic_regression": (
            "Logistic Regression",
            "linear",
            Pipeline(
                steps=[
                    ("scaler", StandardScaler()),
                    (
                        "clf",
                        LogisticRegression(
                            class_weight="balanced",
                            max_iter=1000,
                            C=1.0,
                            random_state=seed,
                        ),
                    ),
                ]
            ),
        ),
        "random_forest": (
            "Random Forest",
            "tree",
            RandomForestClassifier(
                n_estimators=140,
                max_depth=14,
                min_samples_leaf=4,
                class_weight="balanced_subsample",
                random_state=seed,
                n_jobs=-1,
            ),
        ),
        "xgboost": (
            "XGBoost",
            "tree",
            XGBClassifier(
                n_estimators=180,
                max_depth=5,
                learning_rate=0.08,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_lambda=1.5,
                scale_pos_weight=scale_pos_weight,
                eval_metric="logloss",
                random_state=seed,
                n_jobs=4,
            ),
        ),
    }

    rng = np.random.default_rng(seed)
    bg_size = min(150, len(x_train))
    bg_idx = rng.choice(len(x_train), size=bg_size, replace=False)
    x_bg = x_train.iloc[bg_idx].copy()

    sample_size = min(220, len(x_test))
    sample_idx = rng.choice(len(x_test), size=sample_size, replace=False)
    x_shap_sample = x_test.iloc[sample_idx].copy()

    # Save small background sample for runtime LinearExplainer SHAP parity
    background_path = artifacts_dir / "shap_background.joblib"
    joblib.dump(x_bg, background_path)

    model_entries: list[dict[str, Any]] = []
    trained_at = datetime.now(UTC).isoformat()
    version_tag = datetime.now(UTC).strftime("%Y%m%d.%H%M%S")

    for model_key, (display_name, family, estimator) in candidates.items():
        print(f"[train] Fitting {display_name} on {len(x_train)} rows ({pos} fraud, scale_pos_weight={scale_pos_weight:.2f})...")
        estimator.fit(x_train.to_numpy(dtype=np.float64), y_train)

        val_probs = estimator.predict_proba(x_val.to_numpy(dtype=np.float64))[:, 1]
        best_thr, threshold_sweep = find_optimal_threshold(y_val, val_probs)
        val_metrics = evaluate_predictions(y_val, val_probs, best_thr)

        test_probs = estimator.predict_proba(x_test.to_numpy(dtype=np.float64))[:, 1]
        test_metrics = evaluate_predictions(y_test, test_probs, best_thr)

        global_shap = compute_global_shap_importance(model_key, estimator, x_shap_sample, x_bg)

        artifact_filename = f"{model_key}.joblib"
        joblib.dump(estimator, artifacts_dir / artifact_filename)

        entry = {
            "model_key": model_key,
            "name": display_name,
            "family": family,
            "version": version_tag,
            "artifact_path": artifact_filename,
            "dataset_source": dataset_source,
            "dataset_label": dataset_label,
            "trained_at": trained_at,
            "optimal_threshold": best_thr,
            "class_weight_strategy": "balanced" if model_key != "xgboost" else f"scale_pos_weight={scale_pos_weight:.2f}",
            "split_summary": {
                "strategy": "time_based_step_split",
                "train_rows": len(train_df),
                "train_fraud": int(y_train.sum()),
                "train_steps": [int(train_df["step"].min()), int(train_df["step"].max())],
                "val_rows": len(val_df),
                "val_fraud": int(y_val.sum()),
                "val_steps": [int(val_df["step"].min()), int(val_df["step"].max())],
                "test_rows": len(test_df),
                "test_fraud": int(y_test.sum()),
                "test_steps": [int(test_df["step"].min()), int(test_df["step"].max())],
            },
            "val_metrics": val_metrics,
            "test_metrics": test_metrics,
            "threshold_sweep": threshold_sweep,
            "global_feature_importance": global_shap,
            "feature_columns": FEATURE_COLUMNS,
            "is_champion": False,
        }
        model_entries.append(entry)
        print(
            f"[eval] {display_name}: PR-AUC={test_metrics['pr_auc']:.4f} "
            f"ROC-AUC={test_metrics['roc_auc']:.4f} F1={test_metrics['f1_score']:.4f} "
            f"P={test_metrics['precision']:.4f} R={test_metrics['recall']:.4f} thr={best_thr:.3f}"
        )

    # Champion selection strictly on VALIDATION PR-AUC (best for imbalanced fraud), tie-broken by F1.
    champion = max(
        model_entries,
        key=lambda m: (m["val_metrics"]["pr_auc"], m["val_metrics"]["f1_score"], m["val_metrics"]["roc_auc"]),
    )
    champion["is_champion"] = True

    # Also train dedicated pre-payment models (strictly excluding future-derived balance features)
    x_train_pre = build_pre_payment_feature_frame(train_df)
    x_val_pre = build_pre_payment_feature_frame(val_df)
    x_test_pre = build_pre_payment_feature_frame(test_df)
    x_bg_pre = x_train_pre.iloc[bg_idx].copy()
    x_shap_pre = x_test_pre.iloc[sample_idx].copy()
    joblib.dump(x_bg_pre, artifacts_dir / "pre_shap_background.joblib")

    pre_candidates: dict[str, tuple[str, str, Any]] = {
        "logistic_regression": (
            "Logistic Regression (Pre-Payment)",
            "linear",
            Pipeline(
                steps=[
                    ("scaler", StandardScaler()),
                    ("clf", LogisticRegression(class_weight="balanced", max_iter=1000, C=1.0, random_state=seed)),
                ]
            ),
        ),
        "random_forest": (
            "Random Forest (Pre-Payment)",
            "tree",
            RandomForestClassifier(
                n_estimators=140,
                max_depth=14,
                min_samples_leaf=4,
                class_weight="balanced_subsample",
                random_state=seed,
                n_jobs=-1,
            ),
        ),
        "xgboost": (
            "XGBoost (Pre-Payment)",
            "tree",
            XGBClassifier(
                n_estimators=180,
                max_depth=5,
                learning_rate=0.08,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_lambda=1.5,
                scale_pos_weight=scale_pos_weight,
                eval_metric="logloss",
                random_state=seed,
                n_jobs=4,
            ),
        ),
    }

    pre_entries: list[dict[str, Any]] = []
    for model_key, (display_name, family, estimator) in pre_candidates.items():
        estimator.fit(x_train_pre.to_numpy(dtype=np.float64), y_train)
        val_probs = estimator.predict_proba(x_val_pre.to_numpy(dtype=np.float64))[:, 1]
        best_thr, threshold_sweep = find_optimal_threshold(y_val, val_probs)
        val_metrics = evaluate_predictions(y_val, val_probs, best_thr)
        test_probs = estimator.predict_proba(x_test_pre.to_numpy(dtype=np.float64))[:, 1]
        test_metrics = evaluate_predictions(y_test, test_probs, best_thr)
        global_shap = compute_global_shap_importance(
            model_key, estimator, x_shap_pre, x_bg_pre, feature_columns=PRE_PAYMENT_FEATURE_COLUMNS
        )
        pre_artifact = f"pre_{model_key}.joblib"
        joblib.dump(estimator, artifacts_dir / pre_artifact)
        pre_entries.append(
            {
                "model_key": model_key,
                "name": display_name,
                "family": family,
                "scoring_mode": "pre_payment",
                "version": version_tag,
                "artifact_path": pre_artifact,
                "dataset_source": dataset_source,
                "dataset_label": dataset_label,
                "trained_at": trained_at,
                "optimal_threshold": best_thr,
                "val_metrics": val_metrics,
                "test_metrics": test_metrics,
                "threshold_sweep": threshold_sweep,
                "global_feature_importance": global_shap,
                "feature_columns": PRE_PAYMENT_FEATURE_COLUMNS,
                "is_champion": False,
            }
        )

    pre_champion = max(
        pre_entries,
        key=lambda m: (m["val_metrics"]["pr_auc"], m["val_metrics"]["f1_score"], m["val_metrics"]["roc_auc"]),
    )
    pre_champion["is_champion"] = True

    registry = {
        "schema_version": "2.0",
        "generated_at": trained_at,
        "dataset_source": dataset_source,
        "dataset_label": dataset_label,
        "total_rows": len(df),
        "total_fraud": int(df["isFraud"].sum()),
        "fraud_rate": round(float(df["isFraud"].mean()), 5),
        "leakage_safeguards": [
            "Excluded isFlaggedFraud (legacy PaySim rule flag)",
            "Excluded raw account identifiers (nameOrig, nameDest); used dest_is_merchant prefix only",
            "Strict chronological train/validation/test split grouped by complete step (never splitting a step)",
            "Threshold and champion selected strictly on validation split; test split evaluated once",
            "Separated pre-payment authorization pipeline (no future balance features) from post-payment analysis",
        ],
        "feature_columns": FEATURE_COLUMNS,
        "pre_payment_feature_columns": PRE_PAYMENT_FEATURE_COLUMNS,
        "feature_labels": FEATURE_LABELS,
        "champion_model_key": champion["model_key"],
        "models": model_entries,
        "pre_payment_models": pre_entries,
    }

    registry_path = artifacts_dir / "model_registry.json"
    registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    print(f"[done] Saved registry -> {registry_path} | Champion: {champion['name']}")
    return registry


def write_sample_batch_csv(output_path: Path, seed: int = 99) -> None:
    """Create a small realistic PaySim-schema CSV file for testing batch upload in UI."""
    sample = generate_paysim_benchmark(n_rows=30, fraud_rate=0.2, seed=seed, n_steps=48)
    sample = sample.drop(columns=["isFraud", "isFlaggedFraud"])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sample.to_csv(output_path, index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train RiskLens fraud detection models")
    parser.add_argument("--data", type=Path, default=None, help="Path to PaySim CSV dataset")
    parser.add_argument("--artifacts-dir", type=Path, default=DEFAULT_ARTIFACTS_DIR, help="Output directory for artifacts")
    parser.add_argument("--max-rows", type=int, default=250_000, help="Max rows when loading real PaySim CSV")
    parser.add_argument("--n-synthetic", type=int, default=32_000, help="Rows for synthetic PaySim-schema benchmark")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--write-sample-batch", action="store_true", help="Also emit data/sample_batch.csv")
    args = parser.parse_args()

    train_pipeline(
        data_path=args.data,
        artifacts_dir=args.artifacts_dir,
        max_rows=args.max_rows,
        n_synthetic=args.n_synthetic,
        seed=args.seed,
    )
    if args.write_sample_batch:
        write_sample_batch_csv(Path(__file__).resolve().parent.parent / "data" / "sample_batch.csv")


if __name__ == "__main__":
    main()
