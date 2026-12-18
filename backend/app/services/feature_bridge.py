"""Bridge to shared ml.features module ensuring identical training & inference features."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.features import (
    FEATURE_COLUMNS,
    FEATURE_LABELS,
    HIGH_RISK_TYPES,
    PAYSIM_TYPES,
    build_feature_frame,
    build_single_feature_row,
    compute_candidate_balances,
)


def prepare_inference_features(record: dict[str, Any]) -> pd.DataFrame:
    return build_single_feature_row(record)


__all__ = [
    "FEATURE_COLUMNS",
    "FEATURE_LABELS",
    "HIGH_RISK_TYPES",
    "PAYSIM_TYPES",
    "build_feature_frame",
    "compute_candidate_balances",
    "prepare_inference_features",
]
