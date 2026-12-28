"""Reproducible Phase 4 training, baseline comparison, ablation & evaluation runner.

Trains L3 (1D Conv Autoencoder) and L5 (LightGBM + Isotonic + Split Conformal + TreeSHAP)
strictly on 2023 train-station data, then evaluates honestly on 2024 future-year
(``test_temporal_2024``) and held-out stations (``test_spatial_held_out_2024``).
"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from skyguard_ml.data.real_events import REAL_EVENT_WINDOWS
from skyguard_ml.data.simulator import simulate_network
from skyguard_ml.data.stations import get_stations
from skyguard_ml.eval.baselines import run_threshold_baseline
from skyguard_ml.eval.isolation_forest import run_isolation_forest_baseline
from skyguard_ml.eval.metrics import evaluate_predictions
from skyguard_ml.inject.injector import InjectionConfig, inject_faults
from skyguard_ml.train.l3_autoencoder import TrainedAutoencoder, train_conv1d_autoencoder
from skyguard_ml.train.l5_fusion import CLASS_TO_IDX, train_l5_fusion
from skyguard_ml.types import DataSplit, FaultClass, FaultEvent, StationMeta
from skyguard_worker.pipeline.health import compute_cusum_drift
from skyguard_worker.pipeline.l0_ingest import run_l0_ingest
from skyguard_worker.pipeline.l1_physics import run_l1_physics
from skyguard_worker.pipeline.l2_temporal import (
    StationHarmonicState,
    fit_harmonic_model,
    run_l2_temporal,
)
from skyguard_worker.pipeline.l3_multivariate import (
    CHANNEL_NAMES,
    WINDOW_LEN,
    load_autoencoder_json,
)
from skyguard_worker.pipeline.l4_spatial import NeighbourResidual, run_l4_spatial
from skyguard_worker.pipeline.l5_verdict import (
    L5_CLASSES,
    L5FusionModel,
    build_l5_feature_vector,
    fuse_l0_l4_deterministic,
    load_l5_model_json,
)
from skyguard_worker.pipeline.models import LayerResult, ObservationInput, StationContext


def _station_to_ctx(st: StationMeta) -> StationContext:
    return StationContext(
        station_id=st.id,
        lat=st.lat,
        lon=st.lon,
        elevation_m=st.elevation_m,
        cadence_s=st.cadence_s,
        pressure_type=st.default_pressure_type.value,
        resolution_t_c=st.resolution_t_c,
        resolution_p_hpa=st.resolution_p_hpa,
        resolution_rh_pct=st.resolution_rh_pct,
    )


def _fit_station_harmonics_2023(
    df: pd.DataFrame,
    stations: tuple[StationMeta, ...],
) -> dict[str, StationHarmonicState]:
    """Fit L2 annual/24h/12h harmonic baselines strictly on 2023 observations."""
    cutoff = pd.Timestamp("2024-01-01T00:00:00Z")
    train_year = df[(df["ts"] < cutoff) & (df["ground_truth_class"] == FaultClass.NORMAL.value)]
    states: dict[str, StationHarmonicState] = {}
    for st in stations:
        sub = train_year[train_year["station_id"] == st.id].sort_values("ts")
        if len(sub) < 72:
            states[st.id] = StationHarmonicState()
            continue
        ts_list = [pd.Timestamp(t).to_pydatetime() for t in sub["ts"]]
        t_vals = sub["t_c"].to_numpy(dtype=np.float64).tolist()
        p_vals = sub["p_hpa"].to_numpy(dtype=np.float64).tolist()
        rh_vals = sub["rh_pct"].to_numpy(dtype=np.float64).tolist()
        states[st.id] = StationHarmonicState(
            t_model=fit_harmonic_model(ts_list, t_vals, st.lon, min_scale=1.2),
            p_model=fit_harmonic_model(ts_list, p_vals, st.lon, min_scale=1.0),
            rh_model=fit_harmonic_model(ts_list, rh_vals, st.lon, min_scale=4.0),
        )
    return states


def _build_clean_windows(
    df: pd.DataFrame,
    train_station_ids: set[str],
    *,
    stride: int = 6,
    max_windows: int = 4000,
) -> NDArray[np.float64]:
    cutoff = pd.Timestamp("2024-01-01T00:00:00Z")
    sub = df[(df["ts"] < cutoff) & (df["station_id"].isin(train_station_ids))]
    windows: list[NDArray[np.float64]] = []
    for _sid, grp in sub.groupby("station_id", sort=True):
        g = grp.sort_values("ts")
        arr = g[["t_c", "p_hpa", "rh_pct"]].to_numpy(dtype=np.float64)
        gt = g["ground_truth_class"].to_numpy()
        is_ok = (gt == FaultClass.NORMAL.value) & np.all(np.isfinite(arr), axis=1)
        for end in range(WINDOW_LEN, len(arr) + 1, stride):
            if np.all(is_ok[end - WINDOW_LEN : end]):
                windows.append(arr[end - WINDOW_LEN : end])
    if not windows:
        raise ValueError("No clean 24 h windows found for L3 training.")
    stacked = np.stack(windows, axis=0)
    if len(stacked) > max_windows:
        rng = np.random.default_rng(2026073)
        pick = rng.choice(len(stacked), size=max_windows, replace=False)
        stacked = stacked[pick]
    return stacked


def _build_cascade_cache(
    faulty_df: pd.DataFrame,
    stations: tuple[StationMeta, ...],
    harmonics: dict[str, StationHarmonicState],
    ae_trained: TrainedAutoencoder,
    *,
    start_ts: pd.Timestamp,
    end_ts: pd.Timestamp,
    stride: int = 1,
) -> tuple[pd.DataFrame, list[list[float]], list[dict[str, Any]]]:
    """Compute vectorized L3 errors and L0–L4 LayerResults for every row in [start_ts, end_ts]."""
    ctx_map = {s.id: _station_to_ctx(s) for s in stations}
    window_df = faulty_df[(faulty_df["ts"] >= start_ts) & (faulty_df["ts"] <= end_ts)].copy()
    window_df = window_df.sort_values(["station_id", "ts"]).reset_index(drop=True)

    # Precompute residuals at every timestamp across ALL stations for fast L4 neighbour lookups
    residuals_by_ts: dict[pd.Timestamp, list[NeighbourResidual]] = {}
    station_groups: dict[str, pd.DataFrame] = {}
    station_l3_err: dict[str, tuple[NDArray[np.float64], NDArray[np.float64]]] = {}

    for sid, grp in window_df.groupby("station_id", sort=True):
        s_id = str(sid)
        g = grp.sort_values("ts").reset_index(drop=True)
        station_groups[s_id] = g
        st = ctx_map[s_id]
        h_state = harmonics.get(s_id, StationHarmonicState())

        vals = g[["t_c", "p_hpa", "rh_pct"]].to_numpy(dtype=np.float64)
        ts_arr = g["ts"].tolist()
        n = len(g)

        # Compute harmonic expected values & residuals
        exp_t = np.full(n, np.nan)
        exp_p = np.full(n, np.nan)
        exp_rh = np.full(n, np.nan)
        for i, ts_val in enumerate(ts_arr):
            py_ts = pd.Timestamp(ts_val).to_pydatetime()
            if h_state.t_model is not None:
                exp_t[i] = h_state.t_model.predict(py_ts, st.lon)
            if h_state.p_model is not None:
                exp_p[i] = h_state.p_model.predict(py_ts, st.lon)
            if h_state.rh_model is not None:
                exp_rh[i] = h_state.rh_model.predict(py_ts, st.lon)

        res_t = vals[:, 0] - exp_t
        res_p = vals[:, 1] - exp_p
        res_rh = vals[:, 2] - exp_rh

        for i, ts_val in enumerate(ts_arr):
            if i % stride != 0:
                continue
            r_map: dict[str, float] = {}
            if np.isfinite(res_t[i]):
                r_map["t_c"] = float(res_t[i])
            if np.isfinite(res_p[i]):
                r_map["p_hpa"] = float(res_p[i])
            if np.isfinite(res_rh[i]):
                r_map["rh_pct"] = float(res_rh[i])
            if r_map:
                ts_key = pd.Timestamp(ts_val)
                residuals_by_ts.setdefault(ts_key, []).append(
                    NeighbourResidual(s_id, st.lat, st.lon, st.elevation_m, r_map)
                )

        # Batch L3 autoencoder reconstruction error using NumPy (exact match to worker)
        tot_err = np.full(n, np.nan, dtype=np.float64)
        ch_err = np.full((n, 3), np.nan, dtype=np.float64)
        valid_rows = np.all(np.isfinite(vals), axis=1)
        win_indices: list[int] = []
        win_list: list[NDArray[np.float64]] = []
        for i in range(WINDOW_LEN - 1, n):
            if i % stride != 0:
                continue
            if np.all(valid_rows[i - WINDOW_LEN + 1 : i + 1]):
                win_indices.append(i)
                win_list.append(vals[i - WINDOW_LEN + 1 : i + 1])
        if win_list:
            stacked = np.stack(win_list, axis=0)
            te, ce = ae_trained.window_errors(stacked)
            for idx_pos, row_i in enumerate(win_indices):
                tot_err[row_i] = te[idx_pos]
                ch_err[row_i] = ce[idx_pos]
        station_l3_err[s_id] = (tot_err, ch_err)

    meta_rows: list[dict[str, Any]] = []
    feat_rows: list[list[float]] = []
    layer_records: list[dict[str, Any]] = []

    for s_id, g in station_groups.items():
        st = ctx_map[s_id]
        h_state = harmonics.get(s_id, StationHarmonicState())
        tot_err_arr, ch_err_arr = station_l3_err[s_id]

        vals = g[["t_c", "p_hpa", "rh_pct"]].to_numpy(dtype=np.float64)
        ts_list = [pd.Timestamp(t) for t in g["ts"]]
        gt_list = g["ground_truth_class"].tolist()
        ev_list = (
            g["weather_event_id"].tolist() if "weather_event_id" in g.columns else [""] * len(g)
        )

        obs_cache: list[ObservationInput] = [
            ObservationInput(
                station_id=s_id,
                ts=ts_list[i].to_pydatetime(),
                t_c=None if np.isnan(vals[i, 0]) else float(vals[i, 0]),
                p_hpa=None if np.isnan(vals[i, 1]) else float(vals[i, 1]),
                rh_pct=None if np.isnan(vals[i, 2]) else float(vals[i, 2]),
                pressure_type=st.pressure_type,
                source="skyguard_simulator",
                simulated=True,
            )
            for i in range(len(g))
        ]
        recent_res: dict[str, list[float]] = {"t_c": [], "p_hpa": [], "rh_pct": []}

        for i in range(len(g)):
            obs = obs_cache[i]
            hist = obs_cache[max(0, i - 12) : i]

            if i % stride != 0:
                continue

            l0 = run_l0_ingest(obs, hist, st)
            if l0.suggested_class == "normal":
                l1 = run_l1_physics(obs, hist, st)
                l2 = run_l2_temporal(obs, st.lon, h_state, recent_res)
                # Track capped residuals for drift detection without poisoning on spikes
                rz = l2.details.get("residuals_z", {})
                if isinstance(rz, dict):
                    for ch_k in ("t_c", "p_hpa", "rh_pct"):
                        if ch_k in rz:
                            v = max(-4.0, min(4.0, float(rz[ch_k])))
                            recent_res[ch_k].append(v)
                            if len(recent_res[ch_k]) > 24:
                                recent_res[ch_k].pop(0)
            else:
                l1 = LayerResult("L1", 0.0, "normal")
                l2 = LayerResult("L2", 0.0, "normal")

            # Construct L3 LayerResult using batched autoencoder error + noise ratio
            l3 = LayerResult(
                "L3",
                0.0,
                "normal",
                details={
                    "channel_errors": {"t_c": 0.0, "p_hpa": 0.0, "rh_pct": 0.0},
                    "noise_ratio": 0.0,
                },
            )
            if l0.suggested_class == "normal" and np.isfinite(tot_err_arr[i]):
                ce_row = ch_err_arr[i]
                te_val = float(tot_err_arr[i])
                ratio = te_val / ae_trained.err_threshold
                # Fast high-freq 2nd-diff noise burst check
                noise_scales = (1.6, 1.1, 6.0)
                noise_params: list[str] = []
                max_noise = 0.0
                if i >= 10:
                    for ch_idx, (c_name, sc) in enumerate(
                        zip(CHANNEL_NAMES, noise_scales, strict=True)
                    ):
                        seg = vals[i - 9 : i + 1, ch_idx]
                        if np.all(np.isfinite(seg)):
                            d2 = seg[2:] - 2.0 * seg[1:-1] + seg[:-2]
                            rms = float(np.sqrt(np.mean(d2 * d2)))
                            nr = rms / sc
                            max_noise = max(max_noise, nr)
                            if nr >= 2.6:
                                noise_params.append(c_name)
                ch_dict = {
                    "t_c": float(ce_row[0]),
                    "p_hpa": float(ce_row[1]),
                    "rh_pct": float(ce_row[2]),
                }
                if noise_params:
                    l3 = LayerResult(
                        "L3",
                        min(1.0, 0.58 + 0.1 * (max_noise - 2.6)),
                        "noise_burst",
                        tuple(noise_params),
                        details={"channel_errors": ch_dict, "noise_ratio": max_noise},
                    )
                else:
                    flagged_ch = tuple(
                        CHANNEL_NAMES[c]
                        for c in range(3)
                        if ce_row[c] > ae_trained.channel_thresholds[c]
                    )
                    if ratio >= 1.0 or flagged_ch:
                        l3 = LayerResult(
                            "L3",
                            min(1.0, 0.50 + 0.18 * max(ratio - 1.0, 0.0)),
                            "noise_burst" if max_noise >= 2.1 else "step_bias",
                            flagged_ch or (CHANNEL_NAMES[int(np.argmax(ce_row))],),
                            details={"channel_errors": ch_dict, "noise_ratio": max_noise},
                        )
                    else:
                        l3 = LayerResult(
                            "L3",
                            min(0.45, max(0.0, ratio * 0.4)),
                            "normal",
                            details={"channel_errors": ch_dict, "noise_ratio": max_noise},
                        )

            # L4 spatial residual check against same-timestamp neighbours
            target_res: dict[str, float] = {}
            if l0.suggested_class == "normal":
                if h_state.t_model is not None and obs.t_c is not None:
                    target_res["t_c"] = obs.t_c - h_state.t_model.predict(obs.ts, st.lon)
                if h_state.p_model is not None and obs.p_hpa is not None:
                    target_res["p_hpa"] = obs.p_hpa - h_state.p_model.predict(obs.ts, st.lon)
                if h_state.rh_model is not None and obs.rh_pct is not None:
                    target_res["rh_pct"] = obs.rh_pct - h_state.rh_model.predict(obs.ts, st.lon)

            nbs = residuals_by_ts.get(ts_list[i], [])
            l4 = (
                run_l4_spatial(st, target_res, nbs)
                if (l0.suggested_class == "normal" and target_res)
                else LayerResult("L4", 0.0, "normal", details={"neighbours_used": 0})
            )

            meta_rows.append(
                {
                    "station_id": s_id,
                    "ts": ts_list[i],
                    "ground_truth_class": gt_list[i],
                    "weather_event_id": ev_list[i],
                }
            )
            feat_rows.append(build_l5_feature_vector(l0, l1, l2, l3, l4))
            layer_records.append({"L0": l0, "L1": l1, "L2": l2, "L3": l3, "L4": l4})

    return pd.DataFrame(meta_rows), feat_rows, layer_records


def _slice_events_for_meta(
    meta_df: pd.DataFrame,
    events: list[FaultEvent],
    station_ids: set[str],
) -> tuple[pd.DataFrame, list[FaultEvent]]:
    sub_df = meta_df[meta_df["station_id"].isin(station_ids)].copy()
    sub_df = sub_df.sort_values(["station_id", "ts"]).reset_index(drop=True)
    index_map: dict[tuple[str, pd.Timestamp], int] = {}
    for sid, grp in sub_df.groupby("station_id", sort=True):
        for rel_i, ts_val in enumerate(grp["ts"]):
            index_map[(str(sid), pd.Timestamp(ts_val))] = rel_i

    sub_events: list[FaultEvent] = []
    for ev in events:
        if ev.station_id not in station_ids:
            continue
        sk = (ev.station_id, pd.Timestamp(ev.start_ts).tz_convert("UTC"))
        ek = (ev.station_id, pd.Timestamp(ev.end_ts).tz_convert("UTC"))
        if sk in index_map and ek in index_map:
            sub_events.append(
                FaultEvent(
                    event_id=ev.event_id,
                    station_id=ev.station_id,
                    fault_class=ev.fault_class,
                    subtype=ev.subtype,
                    parameter=ev.parameter,
                    start_idx=index_map[sk],
                    end_idx=index_map[ek],
                    start_ts=ev.start_ts,
                    end_ts=ev.end_ts,
                    magnitude=ev.magnitude,
                )
            )
    return sub_df, sub_events


def _preds_from_layers(
    meta_df: pd.DataFrame,
    layer_records: list[dict[str, Any]],
    feats: list[list[float]],
    *,
    mode: str,
    l5_model: L5FusionModel | None = None,
    l5_clf: Any | None = None,
    l5_iso: Any | None = None,
) -> pd.DataFrame:
    zero_l = LayerResult("ZERO", 0.0, "normal")
    pred_classes: list[str] = []
    confs: list[float] = []

    batch_l5_cls: list[str] | None = None
    batch_l5_conf: list[float] | None = None
    if mode == "full_l0_l5" and l5_clf is not None and l5_iso is not None and l5_model is not None:
        x_eval = np.asarray(feats, dtype=np.float64)
        probs = np.asarray(l5_clf.predict_proba(x_eval), dtype=np.float64)
        cls_ids = [int(c) for c in l5_clf.classes_]
        anom_cols = [
            j for j, cid in enumerate(cls_ids) if L5_CLASSES[cid] not in {"normal", "weather_event"}
        ]
        raw_anom_p = probs[:, anom_cols].sum(axis=1) if anom_cols else np.zeros(len(x_eval))
        cal_anom_p = np.asarray(l5_iso.predict(raw_anom_p), dtype=np.float64)
        best_pos = np.argmax(probs, axis=1)
        batch_l5_cls = []
        batch_l5_conf = []
        for idx_r in range(len(x_eval)):
            b_idx = int(best_pos[idx_r])
            cls_name = L5_CLASSES[cls_ids[b_idx]]
            cal_p = float(cal_anom_p[idx_r])
            if cls_name not in {"normal", "weather_event"} and cal_p < l5_model.conformal_threshold:
                batch_l5_cls.append("uncertain")
                batch_l5_conf.append(cal_p)
            else:
                batch_l5_cls.append(cls_name)
                batch_l5_conf.append(cal_p)

    for i, rec in enumerate(layer_records):
        l0 = rec["L0"]
        l1 = zero_l if mode == "no_l1" else rec["L1"]
        l2 = zero_l if mode == "no_l2" else rec["L2"]
        l3 = zero_l if mode in {"l0_l2", "no_l3"} else rec["L3"]
        l4 = zero_l if mode in {"l0_l2", "no_l4"} else rec["L4"]

        # Keep L5 evaluation consistent for frozen faults and RH saturation.
        if (
            batch_l5_cls is not None
            and batch_l5_conf is not None
            and l0.suggested_class == "normal"
            and l1.suggested_class == "normal"
        ):
            cls, p_anom = batch_l5_cls[i], batch_l5_conf[i]
        else:
            cls, conf, _params = fuse_l0_l4_deterministic(l0, l1, l2, l3, l4)
            p_anom = (
                conf
                if cls not in {"normal", "weather_event", "uncertain"}
                else max(0.01, 1.0 - conf)
            )
        pred_classes.append(cls)
        confs.append(p_anom)

    out = meta_df[["station_id", "ts"]].copy()
    out["pred_class"] = pred_classes
    out["confidence"] = confs
    return out


def _measure_cusum_drift_delay_days(seed: int = 2026073, trials: int = 10) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    delays_days: list[float] = []
    detected = 0
    for _ in range(trials):
        n_hours = 30 * 24
        noise = rng.normal(0.0, 0.55, size=n_hours)
        drift = np.array([0.1 * (h / 24.0) for h in range(n_hours)])
        _sp, _sn, trig, idx = compute_cusum_drift((noise + drift).tolist(), sigma=0.55)
        if trig and idx is not None:
            detected += 1
            delays_days.append(idx / 24.0)
    return {
        "target_rate_per_day": 0.1,
        "target_max_days": 14.0,
        "trials": trials,
        "detected": detected,
        "median_days": round(float(np.median(delays_days)), 2) if delays_days else None,
        "max_days": round(float(np.max(delays_days)), 2) if delays_days else None,
    }


def _per_event_false_alarms(meta_df: pd.DataFrame, preds_df: pd.DataFrame) -> dict[str, Any]:
    merged = meta_df.merge(preds_df, on=["station_id", "ts"], how="inner")
    out: dict[str, Any] = {}
    for ev in REAL_EVENT_WINDOWS:
        sub = merged[merged["weather_event_id"] == ev.id]
        if sub.empty:
            continue
        flagged = sub["pred_class"].isin(
            {"spike", "frozen", "drift", "step_bias", "noise_burst", "comm_gap", "corrupt"}
        )
        out[ev.id] = {
            "name": ev.name,
            "samples": int(len(sub)),
            "false_alarm_samples": int(flagged.sum()),
            "false_alarm_rate": round(float(flagged.mean()), 4),
        }
    return out


def run_phase4_pipeline(
    *,
    seed: int = 2026073,
    artifacts_dir: Path = Path("ml/artifacts"),
    output_path: Path | None = None,
) -> dict[str, Any]:
    stations = tuple(get_stations())
    train_ids = {s.id for s in stations if s.split == DataSplit.TRAIN}
    held_out_ids = {s.id for s in stations if s.split == DataSplit.HELD_OUT}

    print("1/5 Simulating 30-station Indian AWS network (2023–2024, simulated)...")
    clean_df = simulate_network(
        start="2023-01-01T00:00:00Z",
        end="2024-12-31T23:00:00Z",
        cadence_s=3600,
        stations=stations,
        seed=seed,
        include_weather_events=True,
    )
    injected = inject_faults(clean_df, InjectionConfig(seed=seed))
    harmonics = _fit_station_harmonics_2023(injected.faulty_df, stations)

    print("2/5 Training L3 1D Conv Autoencoder on clean 2023 train-station windows...")
    clean_windows = _build_clean_windows(injected.faulty_df, train_ids, stride=6, max_windows=3500)
    ae_trained = train_conv1d_autoencoder(clean_windows, epochs=10, batch_size=128, seed=seed)
    ae_path = artifacts_dir / "l3_autoencoder.json"
    ae_trained.save_json(ae_path)
    ae_loaded = load_autoencoder_json(ae_path)
    assert ae_loaded is not None

    print("3/5 Extracting L0–L4 features on 2023 train stations & training L5 LightGBM+SHAP...")
    train_2023 = injected.faulty_df[
        (injected.faulty_df["station_id"].isin(train_ids))
        & (injected.faulty_df["ts"] < pd.Timestamp("2024-01-01T00:00:00Z"))
    ]
    tr_meta, tr_feats, _tr_layers = _build_cascade_cache(
        train_2023,
        tuple(s for s in stations if s.id in train_ids),
        harmonics,
        ae_trained,
        start_ts=pd.Timestamp("2023-02-01T00:00:00Z"),
        end_ts=pd.Timestamp("2023-12-31T23:00:00Z"),
        stride=3,
    )
    x_all = np.asarray(tr_feats, dtype=np.float64)
    y_all = np.asarray(
        [CLASS_TO_IDX.get(str(c), 0) for c in tr_meta["ground_truth_class"]],
        dtype=np.int64,
    )
    # Time-ordered split: first 75% train, last 25% calibration for isotonic + conformal
    split_ts = pd.Timestamp("2023-10-01T00:00:00Z")
    is_cal = (tr_meta["ts"] >= split_ts).to_numpy()
    x_tr, y_tr = x_all[~is_cal], y_all[~is_cal]
    x_cal, y_cal = x_all[is_cal], y_all[is_cal]
    clf, iso, l5_artifact = train_l5_fusion(x_tr, y_tr, x_cal, y_cal, seed=seed)
    l5_path = artifacts_dir / "l5_fusion.json"
    l5_artifact.save_json(l5_path)
    l5_loaded = load_l5_model_json(l5_path)
    assert l5_loaded is not None

    print("4/5 Scoring baselines & full L0–L5 cascade on 2024 temporal & spatial splits...")
    test_start = pd.Timestamp("2024-01-01T00:00:00Z")
    test_end = pd.Timestamp("2024-12-31T23:00:00Z")
    test_2024_df = injected.faulty_df[injected.faulty_df["ts"] >= test_start].copy()

    te_meta, te_feats, te_layers = _build_cascade_cache(
        test_2024_df,
        stations,
        harmonics,
        ae_trained,
        start_ts=test_start,
        end_ts=test_end,
        stride=1,
    )

    temp_meta, temp_events = _slice_events_for_meta(te_meta, injected.events, train_ids)
    spat_meta, spat_events = _slice_events_for_meta(te_meta, injected.events, held_out_ids)

    thresh_preds = run_threshold_baseline(test_2024_df)
    iso_preds = run_isolation_forest_baseline(
        injected.faulty_df[
            (injected.faulty_df["station_id"].isin(train_ids))
            & (injected.faulty_df["ts"] < test_start)
        ],
        test_2024_df,
        seed=seed,
    )

    modes = [
        ("skyguard_l0_l2", "l0_l2"),
        ("skyguard_l0_l4", "l0_l4"),
        ("skyguard_full_l0_l5", "full_l0_l5"),
        ("ablation_no_l1", "no_l1"),
        ("ablation_no_l2", "no_l2"),
        ("ablation_no_l3", "no_l3"),
        ("ablation_no_l4", "no_l4"),
    ]

    comparison: dict[str, Any] = {
        "threshold_baseline_v1": {
            "test_temporal_2024": evaluate_predictions(temp_meta, thresh_preds, temp_events),
            "test_spatial_held_out_2024": evaluate_predictions(
                spat_meta, thresh_preds, spat_events
            ),
        },
        "isolation_forest_v1": {
            "test_temporal_2024": evaluate_predictions(temp_meta, iso_preds, temp_events),
            "test_spatial_held_out_2024": evaluate_predictions(spat_meta, iso_preds, spat_events),
        },
    }

    full_preds_df: pd.DataFrame | None = None
    for label, mode in modes:
        preds = _preds_from_layers(
            te_meta,
            te_layers,
            te_feats,
            mode=mode,
            l5_model=l5_loaded,
            l5_clf=clf,
            l5_iso=iso,
        )
        if label == "skyguard_full_l0_l5":
            full_preds_df = preds
        comparison[label] = {
            "test_temporal_2024": evaluate_predictions(temp_meta, preds, temp_events),
            "test_spatial_held_out_2024": evaluate_predictions(spat_meta, preds, spat_events),
        }

    assert full_preds_df is not None
    print("5/5 Running CUSUM drift delay check & saving report...")
    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "data_mode": "simulated",
        "simulated": True,
        "seed": seed,
        "l3_model": {
            "path": str(ae_path).replace("\\", "/"),
            "param_count": ae_loaded.parameter_count(),
            "size_bytes": ae_path.stat().st_size,
            "final_train_mse": round(ae_trained.final_train_mse, 5),
            "err_threshold": round(ae_trained.err_threshold, 5),
        },
        "l5_model": {
            "path": str(l5_path).replace("\\", "/"),
            "size_bytes": l5_path.stat().st_size,
            "conformal_threshold": round(l5_loaded.conformal_threshold, 4),
            "top_shap_features": dict(
                sorted(
                    l5_artifact.shap_importance.items(),
                    key=lambda kv: kv[1],
                    reverse=True,
                )[:8]
            ),
        },
        "drift_cusum_check": _measure_cusum_drift_delay_days(seed=seed),
        "weather_event_breakdown_2024": _per_event_false_alarms(te_meta, full_preds_df),
        "models": comparison,
    }

    out = output_path or (artifacts_dir / "eval_phase4_report.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _print_report(report: dict[str, Any]) -> None:
    print(f"\n=== SkyGuard Phase 4 Honest Evaluation (data_mode={report['data_mode']}) ===")
    print(
        f"L3 AE params={report['l3_model']['param_count']} "
        f"size={report['l3_model']['size_bytes']} B | "
        f"L5 conformal_th={report['l5_model']['conformal_threshold']}"
    )
    print(f"Top TreeSHAP features: {report['l5_model']['top_shap_features']}")
    print(f"CUSUM 0.1 C/day drift check: {report['drift_cusum_check']}")
    print("\n--- test_temporal_2024 ---")
    header = f"{'Model':<24} {'Prec':>6} {'Rec':>6} {'F1':>6} {'FA_cln':>7} {'FA_wx':>7} {'ECE':>6}"
    print(header)
    for name, splits in report["models"].items():
        m = splits["test_temporal_2024"]
        em, fa, cal = m["event_metrics"], m["false_alarms"], m["calibration"]
        print(
            f"{name:<24} {em['precision']:>6.3f} {em['recall']:>6.3f} {em['f1']:>6.3f} "
            f"{fa['clean_per_station_week']:>7.3f} {fa['weather_event_per_station_week']:>7.3f} "
            f"{cal['ece_10_bins']:>6.3f}"
        )
    print("\n--- test_spatial_held_out_2024 ---")
    print(header)
    for name, splits in report["models"].items():
        m = splits["test_spatial_held_out_2024"]
        em, fa, cal = m["event_metrics"], m["false_alarms"], m["calibration"]
        print(
            f"{name:<24} {em['precision']:>6.3f} {em['recall']:>6.3f} {em['f1']:>6.3f} "
            f"{fa['clean_per_station_week']:>7.3f} {fa['weather_event_per_station_week']:>7.3f} "
            f"{cal['ece_10_bins']:>6.3f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SkyGuard Phase 4 training & evaluation.")
    parser.add_argument("--seed", type=int, default=2026073)
    parser.add_argument("--artifacts-dir", type=Path, default=Path("ml/artifacts"))
    parser.add_argument("--output", type=Path, default=Path("ml/artifacts/eval_phase4_report.json"))
    args = parser.parse_args()
    report = run_phase4_pipeline(
        seed=args.seed, artifacts_dir=args.artifacts_dir, output_path=args.output
    )
    _print_report(report)
    print(f"\nSaved Phase 4 report to {args.output}")


if __name__ == "__main__":
    main()
