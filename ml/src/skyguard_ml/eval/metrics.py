"""Event-level evaluation metrics, confusion matrix, delay, and calibration error."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from skyguard_ml.types import ANOMALY_CLASSES, FaultClass, FaultEvent

_ANOMALY_VALUES = frozenset(c.value for c in ANOMALY_CLASSES)
_EVAL_LABELS = [c.value for c in FaultClass]


@dataclass(frozen=True, slots=True)
class ClassMetrics:
    support: int
    detected: int
    event_recall: float


def _contiguous_runs(flags: np.ndarray) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for i, flag in enumerate(flags):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(flags) - 1))
    return runs


def expected_calibration_error(
    y_true_binary: np.ndarray,
    confidences: np.ndarray,
    bins: int = 10,
) -> float:
    """Compute binary Expected Calibration Error (ECE) over equal-width bins."""
    if len(y_true_binary) == 0:
        return 0.0
    y = y_true_binary.astype(np.float64)
    p = np.clip(confidences.astype(np.float64), 0.0, 1.0)
    edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    n = float(len(y))
    for i in range(bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (p >= lo) & (p <= hi if i == bins - 1 else p < hi)
        if not np.any(mask):
            continue
        bin_acc = float(np.mean(y[mask]))
        bin_conf = float(np.mean(p[mask]))
        ece += (float(np.sum(mask)) / n) * abs(bin_acc - bin_conf)
    return ece


def evaluate_predictions(
    truth_df: pd.DataFrame,
    preds_df: pd.DataFrame,
    events: list[FaultEvent],
    *,
    cadence_s: int = 3600,
) -> dict[str, Any]:
    """Compute event-level F1, per-class recall, delay, FA/station-week, confusion, and ECE."""
    merged = truth_df[["station_id", "ts", "ground_truth_class"]].merge(
        preds_df[["station_id", "ts", "pred_class", "confidence"]],
        on=["station_id", "ts"],
        how="inner",
    )
    if merged.empty:
        raise ValueError("No overlapping (station_id, ts) rows between truth and predictions.")

    merged = merged.sort_values(["station_id", "ts"]).reset_index(drop=True)
    steps_per_week = max(1.0, 7.0 * 86400.0 / float(cadence_s))

    # Index merged arrays per station for fast event overlap checks
    by_station: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for sid, grp in merged.groupby("station_id", sort=True):
        gt_arr = grp["ground_truth_class"].to_numpy()
        pr_arr = grp["pred_class"].to_numpy()
        by_station[str(sid)] = (gt_arr, pr_arr)

    tp_events = 0
    delays: list[int] = []
    class_support: dict[str, int] = {}
    class_detected: dict[str, int] = {}

    for ev in events:
        if ev.fault_class not in ANOMALY_CLASSES:
            continue
        if ev.station_id not in by_station:
            continue
        _gt, pr = by_station[ev.station_id]
        if ev.end_idx >= len(pr):
            continue
        slice_pr = pr[ev.start_idx : ev.end_idx + 1]
        is_hit = np.isin(slice_pr, list(_ANOMALY_VALUES))
        cls_name = ev.fault_class.value
        class_support[cls_name] = class_support.get(cls_name, 0) + 1
        if np.any(is_hit):
            tp_events += 1
            class_detected[cls_name] = class_detected.get(cls_name, 0) + 1
            first_offset = int(np.flatnonzero(is_hit)[0])
            delays.append(first_offset)

    fn_events = sum(class_support.values()) - tp_events

    # False positive events: contiguous predicted anomaly runs not overlapping any GT fault
    fp_events = 0
    clean_steps = 0
    clean_fa_runs = 0
    weather_steps = 0
    weather_fa_steps = 0
    weather_fa_runs = 0

    for _sid, (gt_arr, pr_arr) in by_station.items():
        gt_is_fault = np.isin(gt_arr, list(_ANOMALY_VALUES))
        gt_is_weather = gt_arr == FaultClass.WEATHER_EVENT.value
        gt_is_clean = gt_arr == FaultClass.NORMAL.value
        pr_is_anom = np.isin(pr_arr, list(_ANOMALY_VALUES))

        clean_steps += int(np.sum(gt_is_clean))
        weather_steps += int(np.sum(gt_is_weather))
        weather_fa_steps += int(np.sum(gt_is_weather & pr_is_anom))

        for start, end in _contiguous_runs(pr_is_anom):
            if not np.any(gt_is_fault[start : end + 1]):
                fp_events += 1
                if np.any(gt_is_weather[start : end + 1]):
                    weather_fa_runs += 1
                else:
                    clean_fa_runs += 1

    precision = tp_events / (tp_events + fp_events) if (tp_events + fp_events) > 0 else 0.0
    recall = tp_events / (tp_events + fn_events) if (tp_events + fn_events) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    clean_station_weeks = clean_steps / steps_per_week
    weather_station_weeks = weather_steps / steps_per_week
    fa_per_week_clean = clean_fa_runs / clean_station_weeks if clean_station_weeks > 0 else 0.0
    fa_per_week_weather = (
        weather_fa_runs / weather_station_weeks if weather_station_weeks > 0 else 0.0
    )

    # Sample-level binary ECE
    y_true_bin = np.isin(merged["ground_truth_class"].to_numpy(), list(_ANOMALY_VALUES))
    ece = expected_calibration_error(y_true_bin, merged["confidence"].to_numpy(dtype=np.float64))

    # Per-class confusion matrix (rows = truth, cols = pred)
    confusion: dict[str, dict[str, int]] = {}
    gt_col = merged["ground_truth_class"].to_numpy()
    pr_col = merged["pred_class"].to_numpy()
    for gt_label in _EVAL_LABELS:
        mask = gt_col == gt_label
        if not np.any(mask):
            continue
        counts = pd.Series(pr_col[mask]).value_counts().to_dict()
        confusion[gt_label] = {str(k): int(v) for k, v in counts.items()}

    per_class = {
        cls_name: {
            "support": class_support[cls_name],
            "detected": class_detected.get(cls_name, 0),
            "event_recall": round(
                class_detected.get(cls_name, 0) / class_support[cls_name], 4
            ),
        }
        for cls_name in sorted(class_support)
    }

    return {
        "event_metrics": {
            "tp": tp_events,
            "fp": fp_events,
            "fn": fn_events,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        },
        "detection_delay_samples": {
            "median": float(np.median(delays)) if delays else None,
            "p95": float(np.percentile(delays, 95)) if delays else None,
        },
        "false_alarms": {
            "clean_fa_runs": clean_fa_runs,
            "clean_station_weeks": round(clean_station_weeks, 2),
            "clean_per_station_week": round(fa_per_week_clean, 4),
            "weather_event_fa_runs": weather_fa_runs,
            "weather_event_fa_samples": weather_fa_steps,
            "weather_event_station_weeks": round(weather_station_weeks, 2),
            "weather_event_per_station_week": round(fa_per_week_weather, 4),
        },
        "calibration": {
            "ece_10_bins": round(ece, 4),
        },
        "per_class_recall": per_class,
        "confusion_matrix": confusion,
    }
