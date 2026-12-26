"""ML model loader, registry sync, real-time probability scoring, and SHAP explainer service."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import shap
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ml_model import MLModelRecord
from app.services.feature_bridge import (
    FEATURE_COLUMNS,
    FEATURE_LABELS,
    build_feature_frame,
    prepare_inference_features,
)
from ml.features import (
    PRE_PAYMENT_FEATURE_COLUMNS,
    build_pre_payment_single_row,
    has_observed_post_balances,
)

logger = logging.getLogger(__name__)


class MLModelManager:
    """Thread-safe in-memory cache for trained models and real SHAP explainers."""

    def __init__(self) -> None:
        self._models: dict[str, Any] = {}
        self._explainers: dict[str, Any] = {}
        self._scalers: dict[str, Any] = {}
        self._pre_models: dict[str, Any] = {}
        self._pre_explainers: dict[str, Any] = {}
        self._pre_scalers: dict[str, Any] = {}
        self._pre_thresholds: dict[str, float] = {}
        self._background: Any = None
        self._pre_background: Any = None
        self._registry: dict[str, Any] | None = None
        self._loaded_dir: Path | None = None

    def _artifacts_dir(self) -> Path:
        return get_settings().artifacts_path

    def load_registry(self, force: bool = False) -> dict[str, Any] | None:
        artifacts_dir = self._artifacts_dir()
        reg_path = artifacts_dir / "model_registry.json"
        if not reg_path.exists():
            logger.warning("ML model registry not found at %s", reg_path)
            return None
        if force or self._registry is None or self._loaded_dir != artifacts_dir:
            self._registry = json.loads(reg_path.read_text(encoding="utf-8"))
            self._loaded_dir = artifacts_dir
            self._models.clear()
            self._explainers.clear()
            self._scalers.clear()
            self._pre_models.clear()
            self._pre_explainers.clear()
            self._pre_scalers.clear()
            self._pre_thresholds = {
                entry["model_key"]: float(entry.get("optimal_threshold", 0.5))
                for entry in self._registry.get("pre_payment_models", [])
            }
            bg_path = artifacts_dir / "shap_background.joblib"
            self._background = joblib.load(bg_path) if bg_path.exists() else None
            pre_bg_path = artifacts_dir / "pre_shap_background.joblib"
            self._pre_background = joblib.load(pre_bg_path) if pre_bg_path.exists() else None
        return self._registry

    def sync_registry_to_db(self, db: Session, force_reload: bool = True) -> list[MLModelRecord]:
        registry = self.load_registry(force=force_reload)
        if not registry:
            return []

        existing_records = {m.model_key: m for m in db.scalars(select(MLModelRecord)).all()}
        has_active = any(m.is_active for m in existing_records.values())
        synced: list[MLModelRecord] = []

        for entry in registry.get("models", []):
            key = entry["model_key"]
            test_m = entry.get("test_metrics", {})
            meta = {
                "dataset_total_rows": registry.get("total_rows"),
                "dataset_total_fraud": registry.get("total_fraud"),
                "dataset_fraud_rate": registry.get("fraud_rate"),
                "leakage_safeguards": registry.get("leakage_safeguards", []),
                "split_summary": entry.get("split_summary", {}),
                "val_metrics": entry.get("val_metrics", {}),
                "test_metrics": test_m,
                "threshold_sweep": entry.get("threshold_sweep", []),
                "global_feature_importance": entry.get("global_feature_importance", []),
                "feature_columns": entry.get("feature_columns", FEATURE_COLUMNS),
            }
            record = existing_records.get(key)
            if record is None:
                record = MLModelRecord(
                    model_key=key,
                    name=entry["name"],
                    family=entry["family"],
                    version=entry["version"],
                    artifact_path=entry["artifact_path"],
                    dataset_source=entry["dataset_source"],
                    dataset_label=entry["dataset_label"],
                    class_weight_strategy=entry["class_weight_strategy"],
                    optimal_threshold=float(entry["optimal_threshold"]),
                    precision=float(test_m.get("precision", 0.0)),
                    recall=float(test_m.get("recall", 0.0)),
                    f1_score=float(test_m.get("f1_score", 0.0)),
                    pr_auc=float(test_m.get("pr_auc", 0.0)),
                    roc_auc=float(test_m.get("roc_auc", 0.0)),
                    is_champion=bool(entry.get("is_champion", False)),
                    is_active=(not has_active) and bool(entry.get("is_champion", False)),
                    metadata_json=meta,
                    trained_at=entry["trained_at"],
                    synced_at=datetime.now(UTC),
                )
                db.add(record)
            else:
                record.name = entry["name"]
                record.family = entry["family"]
                record.version = entry["version"]
                record.artifact_path = entry["artifact_path"]
                record.dataset_source = entry["dataset_source"]
                record.dataset_label = entry["dataset_label"]
                record.class_weight_strategy = entry["class_weight_strategy"]
                record.optimal_threshold = float(entry["optimal_threshold"])
                record.precision = float(test_m.get("precision", 0.0))
                record.recall = float(test_m.get("recall", 0.0))
                record.f1_score = float(test_m.get("f1_score", 0.0))
                record.pr_auc = float(test_m.get("pr_auc", 0.0))
                record.roc_auc = float(test_m.get("roc_auc", 0.0))
                record.is_champion = bool(entry.get("is_champion", False))
                record.metadata_json = meta
                record.trained_at = entry["trained_at"]
                record.synced_at = datetime.now(UTC)
            synced.append(record)

        db.commit()
        for rec in synced:
            db.refresh(rec)

        if synced and not any(rec.is_active for rec in synced):
            champ = next((r for r in synced if r.is_champion), synced[0])
            champ.is_active = True
            db.commit()
            db.refresh(champ)

        return synced

    def _get_model_and_explainer(self, model_record: MLModelRecord) -> tuple[Any, Any, Any]:
        key = model_record.model_key
        if key not in self._models:
            artifact_file = self._artifacts_dir() / model_record.artifact_path
            if not artifact_file.exists():
                raise FileNotFoundError(f"Model artifact missing: {artifact_file}")
            fitted = joblib.load(artifact_file)
            self._models[key] = fitted

            if model_record.family == "linear":
                scaler = fitted.named_steps["scaler"]
                clf = fitted.named_steps["clf"]
                self._scalers[key] = scaler
                if self._background is not None:
                    bg_scaled = scaler.transform(self._background.to_numpy(dtype=np.float64))
                else:
                    bg_scaled = np.zeros((1, len(FEATURE_COLUMNS)), dtype=np.float64)
                self._explainers[key] = shap.LinearExplainer(clf, bg_scaled)
            else:
                self._scalers[key] = None
                self._explainers[key] = shap.TreeExplainer(fitted)

        return self._models[key], self._explainers[key], self._scalers.get(key)

    def _get_pre_model_and_explainer(self, model_record: MLModelRecord) -> tuple[Any, Any, Any] | None:
        key = model_record.model_key
        pre_file = self._artifacts_dir() / f"pre_{key}.joblib"
        if not pre_file.exists():
            return None
        if key not in self._pre_models:
            fitted = joblib.load(pre_file)
            self._pre_models[key] = fitted
            if model_record.family == "linear":
                scaler = fitted.named_steps["scaler"]
                clf = fitted.named_steps["clf"]
                self._pre_scalers[key] = scaler
                if self._pre_background is not None:
                    bg_scaled = scaler.transform(self._pre_background.to_numpy(dtype=np.float64))
                else:
                    bg_scaled = np.zeros((1, len(PRE_PAYMENT_FEATURE_COLUMNS)), dtype=np.float64)
                self._pre_explainers[key] = shap.LinearExplainer(clf, bg_scaled)
            else:
                self._pre_scalers[key] = None
                self._pre_explainers[key] = shap.TreeExplainer(fitted)
        return self._pre_models[key], self._pre_explainers[key], self._pre_scalers.get(key)

    def predict_and_explain(
        self,
        record: dict[str, Any],
        model_record: MLModelRecord | None,
        top_k: int = 8,
    ) -> dict[str, Any]:
        if model_record is None:
            return {
                "model_key": "unavailable",
                "scoring_mode": "rules_only",
                "probability": 0.0,
                "ml_score": 0.0,
                "shap_explanation": [],
                "shap_base_value": None,
                "optimal_threshold": 0.5,
            }

        observed_post = has_observed_post_balances(record)
        pre_bundle = None if observed_post else self._get_pre_model_and_explainer(model_record)

        if pre_bundle is not None:
            x_df = build_pre_payment_single_row(record)
            x_np = x_df.to_numpy(dtype=np.float64)
            model, explainer, scaler = pre_bundle
            feat_cols = PRE_PAYMENT_FEATURE_COLUMNS
            scoring_mode = "pre_payment"
            opt_thr = self._pre_thresholds.get(model_record.model_key, float(model_record.optimal_threshold))
        else:
            x_df = prepare_inference_features(record)
            x_np = x_df.to_numpy(dtype=np.float64)
            model, explainer, scaler = self._get_model_and_explainer(model_record)
            feat_cols = FEATURE_COLUMNS
            scoring_mode = "post_payment" if observed_post else "post_payment_calculated_fallback"
            opt_thr = float(model_record.optimal_threshold)

        prob = float(model.predict_proba(x_np)[0, 1])

        try:
            if scaler is not None:
                shap_raw = explainer.shap_values(scaler.transform(x_np))
            else:
                shap_raw = explainer.shap_values(x_np)

            if isinstance(shap_raw, list):
                sv = np.asarray(shap_raw[1][0], dtype=np.float64)
                expected = explainer.expected_value
                base_val = float(expected[1] if isinstance(expected, (list, np.ndarray)) else expected)
            else:
                arr = np.asarray(shap_raw, dtype=np.float64)
                if arr.ndim == 3:
                    sv = arr[0, :, 1]
                    expected = explainer.expected_value
                    base_val = float(expected[1] if isinstance(expected, (list, np.ndarray)) and len(expected) > 1 else expected[0])
                else:
                    sv = arr[0]
                    expected = explainer.expected_value
                    base_val = float(np.ravel(expected)[0])

            items = []
            for idx, col in enumerate(feat_cols):
                impact = float(sv[idx])
                if abs(impact) < 1e-6:
                    continue
                items.append(
                    {
                        "feature": col,
                        "label": FEATURE_LABELS.get(col, col),
                        "value": round(float(x_np[0, idx]), 4),
                        "impact": round(impact, 5),
                        "direction": "increases_risk" if impact >= 0 else "decreases_risk",
                    }
                )
            items.sort(key=lambda item: abs(item["impact"]), reverse=True)
            explanation = items[:top_k]
        except Exception:  # pragma: no cover - defensive runtime safeguard
            logger.exception("SHAP explanation failed for %s", model_record.model_key)
            explanation = []
            base_val = None

        return {
            "model_key": model_record.model_key,
            "scoring_mode": scoring_mode,
            "probability": round(prob, 5),
            "ml_score": round(prob * 100.0, 2),
            "shap_explanation": explanation,
            "shap_base_value": round(base_val, 5) if base_val is not None else None,
            "optimal_threshold": opt_thr,
        }

    def predict_batch(
        self,
        records: list[dict[str, Any]],
        model_record: MLModelRecord | None,
        top_k: int = 6,
    ) -> list[dict[str, Any]]:
        if not records:
            return []
        if model_record is None:
            return [
                {
                    "model_key": "unavailable",
                    "probability": 0.0,
                    "ml_score": 0.0,
                    "shap_explanation": [],
                    "shap_base_value": None,
                    "optimal_threshold": 0.5,
                }
                for _ in records
            ]

        import pandas as pd


        df = pd.DataFrame(records)
        x_df = build_feature_frame(df)
        x_np = x_df.to_numpy(dtype=np.float64)
        model, explainer, scaler = self._get_model_and_explainer(model_record)

        probs = model.predict_proba(x_np)[:, 1]
        if scaler is not None:
            shap_raw = explainer.shap_values(scaler.transform(x_np))
        else:
            shap_raw = explainer.shap_values(x_np)

        if isinstance(shap_raw, list):
            shap_mat = np.asarray(shap_raw[1], dtype=np.float64)
            expected = explainer.expected_value
            base_val = float(expected[1] if isinstance(expected, (list, np.ndarray)) else expected)
        else:
            arr = np.asarray(shap_raw, dtype=np.float64)
            if arr.ndim == 3:
                shap_mat = arr[:, :, 1]
                expected = explainer.expected_value
                base_val = float(expected[1] if isinstance(expected, (list, np.ndarray)) and len(expected) > 1 else expected[0])
            else:
                shap_mat = arr
                expected = explainer.expected_value
                base_val = float(np.ravel(expected)[0])

        outputs: list[dict[str, Any]] = []
        for row_idx in range(len(records)):
            sv = shap_mat[row_idx]
            items = [
                {
                    "feature": FEATURE_COLUMNS[col_idx],
                    "label": FEATURE_LABELS.get(FEATURE_COLUMNS[col_idx], FEATURE_COLUMNS[col_idx]),
                    "value": round(float(x_np[row_idx, col_idx]), 4),
                    "impact": round(float(sv[col_idx]), 5),
                    "direction": "increases_risk" if sv[col_idx] >= 0 else "decreases_risk",
                }
                for col_idx in range(len(FEATURE_COLUMNS))
                if abs(float(sv[col_idx])) >= 1e-6
            ]
            items.sort(key=lambda item: abs(item["impact"]), reverse=True)
            prob = float(probs[row_idx])
            outputs.append(
                {
                    "model_key": model_record.model_key,
                    "probability": round(prob, 5),
                    "ml_score": round(prob * 100.0, 2),
                    "shap_explanation": items[:top_k],
                    "shap_base_value": round(base_val, 5),
                    "optimal_threshold": float(model_record.optimal_threshold),
                }
            )
        return outputs


ml_manager = MLModelManager()
