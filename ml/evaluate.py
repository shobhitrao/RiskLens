"""Evaluation metrics, curve downsampling, and validation threshold optimization."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


def downsample_curve(xs: np.ndarray, ys: np.ndarray, max_points: int = 80) -> list[dict[str, float]]:
    if len(xs) == 0:
        return []
    if len(xs) <= max_points:
        indices = np.arange(len(xs))
    else:
        indices = np.unique(np.linspace(0, len(xs) - 1, max_points, dtype=int))
    return [
        {"x": round(float(xs[i]), 5), "y": round(float(ys[i]), 5)}
        for i in indices
    ]


def find_optimal_threshold(y_true: np.ndarray, y_prob: np.ndarray) -> tuple[float, list[dict[str, float]]]:
    """Optimize fraud classification threshold strictly on validation predictions (max F1)."""
    thresholds = np.linspace(0.05, 0.95, 37)
    sweep: list[dict[str, float]] = []
    best_threshold = 0.5
    best_f1 = -1.0

    for thr in thresholds:
        preds = (y_prob >= thr).astype(int)
        prec = float(precision_score(y_true, preds, zero_division=0))
        rec = float(recall_score(y_true, preds, zero_division=0))
        f1 = float(f1_score(y_true, preds, zero_division=0))
        sweep.append(
            {
                "threshold": round(float(thr), 3),
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
            }
        )
        if f1 > best_f1:
            best_f1 = f1
            best_threshold = float(thr)

    return round(best_threshold, 3), sweep


def evaluate_predictions(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute complete classification evaluation metrics on a split."""
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))

    has_both_classes = len(np.unique(y_true)) == 2
    roc_auc = float(roc_auc_score(y_true, y_prob)) if has_both_classes else 0.0
    pr_auc = float(average_precision_score(y_true, y_prob)) if has_both_classes else 0.0

    if has_both_classes:
        fpr, tpr, _ = roc_curve(y_true, y_prob)
        roc_points = downsample_curve(fpr, tpr, max_points=60)
        prec_curve, rec_curve, _ = precision_recall_curve(y_true, y_prob)
        pr_points = downsample_curve(rec_curve[::-1], prec_curve[::-1], max_points=60)
    else:
        roc_points = []
        pr_points = []

    return {
        "threshold": round(float(threshold), 3),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "roc_curve": roc_points,
        "pr_curve": pr_points,
        "support_positive": int(np.sum(y_true == 1)),
        "support_negative": int(np.sum(y_true == 0)),
    }
