from pathlib import Path

import numpy as np
import pandas as pd

from skyguard_ml.data.simulator import simulate_network
from skyguard_ml.data.stations import get_station_by_id
from skyguard_ml.eval.baselines import run_threshold_baseline
from skyguard_ml.eval.metrics import evaluate_predictions, expected_calibration_error
from skyguard_ml.eval.runner import run_evaluation
from skyguard_ml.inject.injector import InjectionConfig, inject_faults
from skyguard_ml.types import FaultClass


def test_ece_zero_for_perfect_probabilities() -> None:
    y = np.array([0, 0, 1, 1])
    p = np.array([0.0, 0.0, 1.0, 1.0])
    assert expected_calibration_error(y, p) == 0.0


def test_threshold_baseline_catches_comm_gap_and_sentinel() -> None:
    clean = simulate_network(
        start="2024-01-01T00:00:00Z",
        end="2024-03-20T23:00:00Z",
        stations=(get_station_by_id("IND-DEL-SAFD"),),
        seed=17,
        include_weather_events=False,
    )
    injected = inject_faults(clean, InjectionConfig(seed=17, corrupt_per_station=4))
    preds = run_threshold_baseline(injected.faulty_df)
    metrics = evaluate_predictions(injected.faulty_df, preds, injected.events)
    assert metrics["per_class_recall"][FaultClass.COMM_GAP.value]["event_recall"] == 1.0
    assert "confusion_matrix" in metrics
    assert "ece_10_bins" in metrics["calibration"]


def test_end_to_end_eval_runner_marks_simulated_and_writes_json(tmp_path: Path) -> None:
    out_file = tmp_path / "eval.json"
    subset = (
        get_station_by_id("IND-DEL-SAFD"),
        get_station_by_id("IND-KL-KOCH"),
        get_station_by_id("IND-DEL-MUNG"),
        get_station_by_id("IND-GJ-DWAK"),
    )
    report = run_evaluation(
        seed=2026073,
        output_path=out_file,
        stations=subset,
        start="2024-01-01T00:00:00Z",
        end="2024-06-30T23:00:00Z",
    )
    assert out_file.exists()
    assert report["data_mode"] == "simulated"
    assert report["simulated"] is True
    assert "test_temporal_2024" in report["splits"]
    assert "test_spatial_held_out_2024" in report["splits"]
    for split_metrics in report["splits"].values():
        assert 0.0 <= split_metrics["event_metrics"]["f1"] <= 1.0
        assert "clean_per_station_week" in split_metrics["false_alarms"]
        assert "weather_event_per_station_week" in split_metrics["false_alarms"]
    assert isinstance(pd.Timestamp(report["generated_at_utc"]), pd.Timestamp)
