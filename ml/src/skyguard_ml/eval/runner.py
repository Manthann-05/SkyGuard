"""Reproducible Phase 2 evaluation runner (`make eval`).

Scores the threshold-only baseline on both future-year temporal and held-out station splits
using the seeded simulator and explicitly labels output data_mode='simulated'.
"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from skyguard_ml.data.simulator import simulate_network
from skyguard_ml.data.stations import get_stations
from skyguard_ml.eval.baselines import run_threshold_baseline
from skyguard_ml.eval.metrics import evaluate_predictions
from skyguard_ml.inject.injector import InjectionConfig, inject_faults
from skyguard_ml.types import DataSplit, FaultEvent, StationMeta


def _slice_split(
    df: pd.DataFrame,
    events: list[FaultEvent],
    station_ids: set[str],
    start_ts: pd.Timestamp,
    end_ts: pd.Timestamp,
) -> tuple[pd.DataFrame, list[FaultEvent]]:
    sub_df = df[
        (df["station_id"].isin(station_ids)) & (df["ts"] >= start_ts) & (df["ts"] <= end_ts)
    ].copy()
    sub_df = sub_df.sort_values(["station_id", "ts"]).reset_index(drop=True)
    # Recompute relative indices inside the sliced per-station frames
    index_map: dict[tuple[str, pd.Timestamp], int] = {}
    for sid, grp in sub_df.groupby("station_id", sort=True):
        for rel_i, ts_val in enumerate(grp["ts"]):
            index_map[(str(sid), pd.Timestamp(ts_val))] = rel_i

    sub_events: list[FaultEvent] = []
    for ev in events:
        if ev.station_id not in station_ids:
            continue
        start_key = (ev.station_id, pd.Timestamp(ev.start_ts).tz_convert("UTC"))
        end_key = (ev.station_id, pd.Timestamp(ev.end_ts).tz_convert("UTC"))
        if start_key in index_map and end_key in index_map:
            sub_events.append(
                FaultEvent(
                    event_id=ev.event_id,
                    station_id=ev.station_id,
                    fault_class=ev.fault_class,
                    subtype=ev.subtype,
                    parameter=ev.parameter,
                    start_idx=index_map[start_key],
                    end_idx=index_map[end_key],
                    start_ts=ev.start_ts,
                    end_ts=ev.end_ts,
                    magnitude=ev.magnitude,
                )
            )
    return sub_df, sub_events


def run_evaluation(
    *,
    seed: int = 2026073,
    output_path: Path | None = None,
    stations: tuple[StationMeta, ...] | None = None,
    start: str = "2023-01-01T00:00:00Z",
    end: str = "2024-12-31T23:00:00Z",
) -> dict[str, Any]:
    all_stations = stations or tuple(get_stations())
    clean_df = simulate_network(
        start=start,
        end=end,
        cadence_s=3600,
        stations=all_stations,
        seed=seed,
        include_weather_events=True,
    )
    injected = inject_faults(clean_df, InjectionConfig(seed=seed))
    preds = run_threshold_baseline(injected.faulty_df)

    train_stations = {s.id for s in all_stations if s.split == DataSplit.TRAIN}
    held_out_stations = {s.id for s in all_stations if s.split == DataSplit.HELD_OUT}
    test_start = pd.Timestamp("2024-01-01T00:00:00Z")
    test_end = pd.Timestamp("2024-12-31T23:00:00Z")

    temporal_df, temporal_events = _slice_split(
        injected.faulty_df, injected.events, train_stations, test_start, test_end
    )
    spatial_df, spatial_events = _slice_split(
        injected.faulty_df, injected.events, held_out_stations, test_start, test_end
    )

    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "model": "threshold_baseline_v1",
        "data_mode": "simulated",
        "simulated": True,
        "seed": seed,
        "note": (
            "Reproducible offline benchmark on seeded simulated Indian AWS data with "
            "extreme-weather analogs. Real NOAA ISD evaluation is run separately."
        ),
        "packet_anomalies_injected": len(injected.packet_anomalies),
        "splits": {
            "test_temporal_2024": evaluate_predictions(temporal_df, preds, temporal_events),
            "test_spatial_held_out_2024": evaluate_predictions(spatial_df, preds, spatial_events),
        },
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    return report


def _print_summary(report: dict[str, Any]) -> None:
    print(f"SkyGuard Eval Report — model={report['model']} data_mode={report['data_mode']}")
    for split_name, metrics in report["splits"].items():
        em = metrics["event_metrics"]
        fa = metrics["false_alarms"]
        cal = metrics["calibration"]
        print(
            f"\n[{split_name}] Precision={em['precision']:.3f} Recall={em['recall']:.3f} "
            f"Event-F1={em['f1']:.3f} (TP={em['tp']} FP={em['fp']} FN={em['fn']})"
        )
        print(
            f"  FA/stn-wk: clean={fa['clean_per_station_week']:.3f}, "
            f"weather_events={fa['weather_event_per_station_week']:.3f} | "
            f"ECE={cal['ece_10_bins']:.3f}"
        )
        print("  Per-class event recall:")
        for cls_name, vals in metrics["per_class_recall"].items():
            print(
                f"    - {cls_name:<12} {vals['detected']:>2}/{vals['support']:<2} "
                f"({vals['event_recall']:.2%})"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SkyGuard Phase 2 evaluation harness.")
    parser.add_argument("--seed", type=int, default=2026073)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("ml/artifacts/eval_threshold_baseline.json"),
    )
    args = parser.parse_args()
    report = run_evaluation(seed=args.seed, output_path=args.output)
    _print_summary(report)
    print(f"\nSaved report to {args.output}")


if __name__ == "__main__":
    main()
