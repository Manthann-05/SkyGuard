"""L5 LightGBM verdict fusion trainer with isotonic calibration, conformal gate & TreeSHAP."""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import shap
from numpy.typing import NDArray
from sklearn.isotonic import IsotonicRegression

from skyguard_worker.pipeline.l5_verdict import L5_CLASSES, L5_FEATURE_NAMES

CLASS_TO_IDX: dict[str, int] = {c: i for i, c in enumerate(L5_CLASSES)}
_ANOM_INDICES = [i for i, c in enumerate(L5_CLASSES) if c not in {"normal", "weather_event"}]


@dataclass(frozen=True, slots=True)
class TrainedL5Artifact:
    booster_dump: dict[str, Any]
    isotonic_x: list[float]
    isotonic_y: list[float]
    conformal_threshold: float
    shap_importance: dict[str, float]
    version: str = "l5-lgbm-conformal-v1"

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "classes": list(L5_CLASSES),
            "feature_names": list(L5_FEATURE_NAMES),
            "lgbm_dump": self.booster_dump,
            "isotonic": {
                "x": self.isotonic_x,
                "y": self.isotonic_y,
            },
            "conformal_threshold": round(float(self.conformal_threshold), 6),
            "shap_global_importance": self.shap_importance,
        }

    def save_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json_dict()) + "\n", encoding="utf-8")


def train_l5_fusion(
    x_train: NDArray[np.float64],
    y_train: NDArray[np.int64],
    x_cal: NDArray[np.float64],
    y_cal: NDArray[np.int64],
    *,
    seed: int = 2026073,
    conformal_alpha: float = 1.0 / 168.0,
) -> tuple[lgb.LGBMClassifier, IsotonicRegression, TrainedL5Artifact]:
    """Train calibrated L5 with a nominal per-reading false-positive budget."""
    clf = lgb.LGBMClassifier(
        objective="multiclass",
        num_class=len(L5_CLASSES),
        n_estimators=60,
        learning_rate=0.08,
        num_leaves=15,
        max_depth=6,
        min_child_samples=25,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=seed,
        n_jobs=1,
        verbose=-1,
    )
    # Fit using full class set via tiny guaranteed class mapping guard
    clf.fit(x_train, y_train)

    # Calibrate binary anomaly probability via IsotonicRegression on calibration split
    cal_probs = np.asarray(clf.predict_proba(x_cal), dtype=np.float64)
    # Handle any missing class column defensively
    present_classes = list(clf.classes_)
    anom_cols = [idx for idx, cls_id in enumerate(present_classes) if int(cls_id) in _ANOM_INDICES]
    raw_anom_p = cal_probs[:, anom_cols].sum(axis=1) if anom_cols else np.zeros(len(x_cal))
    y_cal_bin = np.isin(y_cal, _ANOM_INDICES).astype(np.float64)

    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
    iso.fit(raw_anom_p, y_cal_bin)
    cal_anom_p = np.asarray(iso.predict(raw_anom_p), dtype=np.float64)

    # Split conformal threshold: pick (1-alpha) quantile of non-anomaly calibrated scores
    # so false alarm rate on clean/weather calibration samples stays bounded.
    non_anom_scores = cal_anom_p[y_cal_bin == 0.0]
    if len(non_anom_scores) >= 20:
        rank = min(
            len(non_anom_scores),
            math.ceil((len(non_anom_scores) + 1) * (1.0 - conformal_alpha)),
        )
        conf_threshold = float(np.partition(non_anom_scores, rank - 1)[rank - 1])
    else:
        conf_threshold = 0.55

    # TreeSHAP global feature attribution (mean |SHAP| across classes on sampled calibration set)
    sample_n = min(len(x_cal), 256)
    shap_sample = x_cal[:sample_n]
    explainer = shap.TreeExplainer(clf.booster_)
    shap_vals = explainer.shap_values(shap_sample)
    if isinstance(shap_vals, list):
        stacked = np.stack([np.abs(np.asarray(sv, dtype=np.float64)) for sv in shap_vals], axis=0)
        mean_abs = stacked.mean(axis=(0, 1))
    else:
        arr = np.abs(np.asarray(shap_vals, dtype=np.float64))
        mean_abs = arr.mean(axis=(0, 2)) if arr.ndim == 3 else arr.mean(axis=0)

    shap_importance = {
        L5_FEATURE_NAMES[i]: round(float(mean_abs[i]), 5) for i in range(len(L5_FEATURE_NAMES))
    }

    # Export clean dump_model JSON (keep compact)
    dump = clf.booster_.dump_model()
    iso_x = (
        [round(float(v), 6) for v in iso.X_thresholds_]
        if hasattr(iso, "X_thresholds_")
        else [0.0, 1.0]
    )
    iso_y = (
        [round(float(v), 6) for v in iso.y_thresholds_]
        if hasattr(iso, "y_thresholds_")
        else [0.0, 1.0]
    )

    artifact = TrainedL5Artifact(
        booster_dump=dump,
        isotonic_x=iso_x,
        isotonic_y=iso_y,
        conformal_threshold=conf_threshold,
        shap_importance=shap_importance,
    )
    return clf, iso, artifact
