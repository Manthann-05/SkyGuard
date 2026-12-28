"""Isolation Forest comparison baseline (PRD §5, deferred from Phase 2)."""

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from skyguard_ml.types import FaultClass

_FEATURES = ("t_c", "p_hpa", "rh_pct")


def run_isolation_forest_baseline(
    train_df: pd.DataFrame,
    eval_df: pd.DataFrame,
    *,
    contamination: float = 0.015,
    seed: int = 2026073,
) -> pd.DataFrame:
    """Fit IsolationForest ONLY on clean training data; score eval rows."""
    clean_train = train_df[train_df["ground_truth_class"] == FaultClass.NORMAL.value].copy()
    clean_train = clean_train.dropna(subset=list(_FEATURES))
    if clean_train.empty:
        raise ValueError("Cannot train IsolationForest with zero clean training rows.")

    x_train = clean_train[list(_FEATURES)].to_numpy(dtype=np.float64)
    # Include simple first-difference features for basic temporal sensitivity
    d_train = np.vstack([np.zeros((1, 3)), np.diff(x_train, axis=0)])
    # Clip diffs across station boundaries
    d_train = np.clip(d_train, -15.0, 15.0)
    feat_train = np.hstack([x_train, d_train])

    model = IsolationForest(
        n_estimators=100,
        contamination=contamination,
        random_state=seed,
        n_jobs=1,
    )
    model.fit(feat_train)

    parts: list[pd.DataFrame] = []
    for _sid, grp in eval_df.groupby("station_id", sort=True):
        g = grp.sort_values("ts").reset_index(drop=True)
        vals = g[list(_FEATURES)].to_numpy(dtype=np.float64)
        missing_all = np.all(np.isnan(vals), axis=1)
        filled = pd.DataFrame(vals, columns=list(_FEATURES)).ffill().bfill().fillna(0.0).to_numpy()
        diffs = np.vstack([np.zeros((1, 3)), np.diff(filled, axis=0)])
        feats = np.hstack([filled, diffs])

        raw_pred = model.predict(feats)  # -1 anomaly, +1 normal
        raw_score = -model.decision_function(feats)  # higher = more anomalous
        conf = np.clip(0.5 + raw_score * 2.5, 0.05, 0.99)

        pred_cls = np.where(raw_pred == -1, FaultClass.STEP_BIAS.value, FaultClass.NORMAL.value)
        pred_cls = np.where(missing_all, FaultClass.COMM_GAP.value, pred_cls)
        conf = np.where(missing_all, 0.99, conf)

        part = g[["station_id", "ts"]].copy()
        part["pred_class"] = pred_cls
        part["confidence"] = conf
        parts.append(part)

    return pd.concat(parts, ignore_index=True)
