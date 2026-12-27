"""Baseline detectors for benchmarking SkyGuard's six-layer cascade."""

import numpy as np
import pandas as pd

from skyguard_ml.physics import (
    MAX_PRESSURE_HPA,
    MAX_RH_PCT,
    MAX_TEMP_C,
    MIN_RH_PCT,
    MIN_STATION_PRESSURE_HPA,
    MIN_TEMP_C,
    is_dew_point_sane,
)
from skyguard_ml.types import FaultClass


def run_threshold_baseline(
    df: pd.DataFrame,
    *,
    max_dt_per_step_c: float = 5.0,
    max_dp_per_step_hpa: float = 6.0,
    max_drh_per_step_pct: float = 25.0,
    frozen_run_len: int = 4,
) -> pd.DataFrame:
    """Simple deterministic threshold-only QC baseline (PRD §5 benchmark).

    Intentionally lacks temporal harmonics, multivariate autoencoder, and spatial neighbours
    so evaluation honestly exposes its weaknesses on drift, step_bias, noise_burst, and storms.
    """
    out_parts: list[pd.DataFrame] = []
    for _station_id, group in df.groupby("station_id", sort=True):
        g = group.sort_values("ts").reset_index(drop=True)
        n = len(g)
        pred_class = np.full(n, FaultClass.NORMAL.value, dtype=object)
        confidence = np.full(n, 0.15, dtype=np.float64)

        t_arr = g["t_c"].to_numpy(dtype=np.float64)
        p_arr = g["p_hpa"].to_numpy(dtype=np.float64)
        rh_arr = g["rh_pct"].to_numpy(dtype=np.float64)

        t_stuck = 1
        p_stuck = 1
        rh_stuck = 1

        for i in range(n):
            t_val = float(t_arr[i])
            p_val = float(p_arr[i])
            rh_val = float(rh_arr[i])

            # 1. Missing communication gap
            if np.isnan(t_val) and np.isnan(p_val) and np.isnan(rh_val):
                pred_class[i] = FaultClass.COMM_GAP.value
                confidence[i] = 0.99
                t_stuck = p_stuck = rh_stuck = 1
                continue

            # 2. Sentinel / gross out-of-range corruption
            gross_bad = (
                (not np.isnan(t_val) and (t_val < MIN_TEMP_C or t_val > MAX_TEMP_C))
                or (
                    not np.isnan(p_val)
                    and (p_val < MIN_STATION_PRESSURE_HPA or p_val > MAX_PRESSURE_HPA)
                )
                or (not np.isnan(rh_val) and (rh_val < MIN_RH_PCT or rh_val > MAX_RH_PCT))
            )
            if gross_bad:
                pred_class[i] = FaultClass.CORRUPT.value
                confidence[i] = 0.95
                continue

            # 3. Dew point sanity
            if (
                not np.isnan(t_val)
                and not np.isnan(rh_val)
                and not is_dew_point_sane(t_val, rh_val)
            ):
                pred_class[i] = FaultClass.CORRUPT.value
                confidence[i] = 0.90
                continue

            if i == 0:
                continue

            # 4. Persistence / frozen sensor (naive — intentionally ignores monsoon RH nuance)
            t_stuck = t_stuck + 1 if (not np.isnan(t_val) and t_val == t_arr[i - 1]) else 1
            p_stuck = p_stuck + 1 if (not np.isnan(p_val) and p_val == p_arr[i - 1]) else 1
            rh_stuck = rh_stuck + 1 if (not np.isnan(rh_val) and rh_val == rh_arr[i - 1]) else 1
            if max(t_stuck, p_stuck, rh_stuck) >= frozen_run_len:
                pred_class[i] = FaultClass.FROZEN.value
                confidence[i] = 0.80
                continue

            # 5. Rate-of-change spike detection
            dt = abs(t_val - float(t_arr[i - 1])) if not np.isnan(t_arr[i - 1]) else 0.0
            dp = abs(p_val - float(p_arr[i - 1])) if not np.isnan(p_arr[i - 1]) else 0.0
            drh = abs(rh_val - float(rh_arr[i - 1])) if not np.isnan(rh_arr[i - 1]) else 0.0
            if dt > max_dt_per_step_c or dp > max_dp_per_step_hpa or drh > max_drh_per_step_pct:
                pred_class[i] = FaultClass.SPIKE.value
                confidence[i] = 0.72
                continue

        part = g[["station_id", "ts"]].copy()
        part["pred_class"] = pred_class
        part["confidence"] = confidence
        out_parts.append(part)

    return pd.concat(out_parts, ignore_index=True)
