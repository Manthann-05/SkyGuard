"""Seeded fault injection engine preserving raw immutable baselines (PRD §5)."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from skyguard_ml.physics import c_to_f
from skyguard_ml.types import FaultClass, FaultEvent, PacketAnomaly, ParameterName


@dataclass(frozen=True, slots=True)
class InjectionConfig:
    seed: int = 2026073
    spikes_per_station: int = 3
    frozen_per_station: int = 2
    drifts_per_station: int = 1
    step_biases_per_station: int = 1
    noise_bursts_per_station: int = 1
    comm_gaps_per_station: int = 2
    corrupt_per_station: int = 2
    cadence_s: int = 3600


@dataclass(frozen=True, slots=True)
class InjectedDataset:
    clean_df: pd.DataFrame
    faulty_df: pd.DataFrame
    events: list[FaultEvent]
    packet_anomalies: list[PacketAnomaly]


def _pick_free_span(
    rng: np.random.Generator,
    occupied: np.ndarray,
    length: int,
    *,
    margin: int = 4,
    max_attempts: int = 80,
) -> int | None:
    n = len(occupied)
    if n <= length + 2 * margin:
        return None
    for _ in range(max_attempts):
        start = int(rng.integers(margin, n - length - margin))
        if not np.any(occupied[start : start + length]):
            return start
    return None


def inject_faults(
    clean_df: pd.DataFrame,
    config: InjectionConfig | None = None,
) -> InjectedDataset:
    """Inject reproducible synthetic sensor/comm faults without mutating clean_df."""
    cfg = config or InjectionConfig()
    rng = np.random.Generator(np.random.PCG64(cfg.seed))

    immutable_clean = clean_df.copy(deep=True)
    faulty_df = clean_df.copy(deep=True)
    if "ground_truth_class" not in faulty_df.columns:
        faulty_df["ground_truth_class"] = FaultClass.NORMAL.value
    faulty_df["fault_event_id"] = ""

    events: list[FaultEvent] = []
    packet_anomalies: list[PacketAnomaly] = []
    steps_per_day = max(1, round(86400.0 / cfg.cadence_s))
    steps_per_hour = max(1, round(3600.0 / cfg.cadence_s))

    event_counter = 0
    params = (ParameterName.T_C.value, ParameterName.P_HPA.value, ParameterName.RH_PCT.value)

    for station_id, group in faulty_df.groupby("station_id", sort=True):
        idx = group.index.to_numpy()
        n = len(idx)
        occupied = np.zeros(n, dtype=bool)
        # Never inject synthetic faults right on top of labelled weather events.
        existing_gt = faulty_df.loc[idx, "ground_truth_class"].to_numpy()
        occupied |= existing_gt == FaultClass.WEATHER_EVENT.value

        stds = {
            p: float(np.nanstd(np.diff(faulty_df.loc[idx, p].to_numpy(dtype=np.float64))))
            or 1.0
            for p in params
        }

        def _record(
            fault_class: FaultClass,
            subtype: str,
            parameter: str,
            rel_start: int,
            rel_end: int,
            magnitude: float | None = None,
            *,
            _idx: np.ndarray = idx,
            _occupied: np.ndarray = occupied,
            _station_id: str = str(station_id),
        ) -> None:
            nonlocal event_counter
            event_counter += 1
            ev_id = f"FLT-{event_counter:05d}"
            span_idx = _idx[rel_start : rel_end + 1]
            _occupied[rel_start : rel_end + 1] = True
            faulty_df.loc[span_idx, "ground_truth_class"] = fault_class.value
            faulty_df.loc[span_idx, "fault_event_id"] = ev_id
            events.append(
                FaultEvent(
                    event_id=ev_id,
                    station_id=_station_id,
                    fault_class=fault_class,
                    subtype=subtype,
                    parameter=parameter,
                    start_idx=int(rel_start),
                    end_idx=int(rel_end),
                    start_ts=pd.Timestamp(faulty_df.loc[_idx[rel_start], "ts"]).to_pydatetime(),
                    end_ts=pd.Timestamp(faulty_df.loc[_idx[rel_end], "ts"]).to_pydatetime(),
                    magnitude=magnitude,
                )
            )

        # 1. Spikes: 1–3 samples, 4–12 residual std deviations
        for _ in range(cfg.spikes_per_station):
            length = int(rng.integers(1, 4))
            start = _pick_free_span(rng, occupied, length)
            if start is None:
                continue
            param = str(rng.choice(params))
            sigma = float(rng.uniform(4.0, 12.0))
            sign = float(rng.choice([-1.0, 1.0]))
            delta = sign * sigma * max(stds[param], 1.5 if param != "rh_pct" else 4.0)
            span_idx = idx[start : start + length]
            faulty_df.loc[span_idx, param] = (
                faulty_df.loc[span_idx, param].to_numpy(dtype=np.float64) + delta
            )
            _record(FaultClass.SPIKE, "spike", param, start, start + length - 1, delta)

        # 2. Frozen sensor: held constant for 3–48 h
        for _ in range(cfg.frozen_per_station):
            hours = int(rng.integers(3, 49))
            length = hours * steps_per_hour
            start = _pick_free_span(rng, occupied, length)
            if start is None:
                continue
            param = str(rng.choice(params))
            stuck_val = float(faulty_df.loc[idx[start], param])
            span_idx = idx[start : start + length]
            faulty_df.loc[span_idx, param] = stuck_val
            _record(FaultClass.FROZEN, "frozen", param, start, start + length - 1, float(hours))

        # 3. Drift: 0.02–0.3 units/day over 2–8 weeks
        for _ in range(cfg.drifts_per_station):
            days = int(rng.integers(14, min(57, max(15, n // (2 * steps_per_day)))))
            length = days * steps_per_day
            start = _pick_free_span(rng, occupied, length)
            if start is None:
                continue
            param = str(rng.choice(params))
            rate_per_day = float(rng.uniform(0.02, 0.30)) * float(rng.choice([-1.0, 1.0]))
            ramp = np.linspace(0.0, rate_per_day * days, length)
            span_idx = idx[start : start + length]
            faulty_df.loc[span_idx, param] = (
                faulty_df.loc[span_idx, param].to_numpy(dtype=np.float64) + ramp
            )
            _record(FaultClass.DRIFT, "drift", param, start, start + length - 1, rate_per_day)

        # 4. Step bias: fixed offset including mandatory +3.0 °C Mungeshpur-style case
        for step_i in range(cfg.step_biases_per_station):
            days = int(rng.integers(2, 10))
            length = days * steps_per_day
            start = _pick_free_span(rng, occupied, length)
            if start is None:
                continue
            if step_i == 0:
                param = ParameterName.T_C.value
                offset = 3.0
                subtype = "step_bias_3c"
            else:
                param = str(rng.choice(params))
                offset = float(rng.uniform(2.5, 6.0)) * float(rng.choice([-1.0, 1.0]))
                subtype = "step_bias"
            span_idx = idx[start : start + length]
            faulty_df.loc[span_idx, param] = (
                faulty_df.loc[span_idx, param].to_numpy(dtype=np.float64) + offset
            )
            _record(FaultClass.STEP_BIAS, subtype, param, start, start + length - 1, offset)

        # 5. Noise burst: variance ×3 to ×10
        for _ in range(cfg.noise_bursts_per_station):
            hours = int(rng.integers(12, 72))
            length = hours * steps_per_hour
            start = _pick_free_span(rng, occupied, length)
            if start is None:
                continue
            param = str(rng.choice(params))
            var_mult = float(rng.uniform(3.0, 10.0))
            noise_std = np.sqrt(var_mult) * max(stds[param], 0.5)
            span_idx = idx[start : start + length]
            faulty_df.loc[span_idx, param] = (
                faulty_df.loc[span_idx, param].to_numpy(dtype=np.float64)
                + rng.normal(0.0, noise_std, size=length)
            )
            _record(
                FaultClass.NOISE_BURST,
                "noise_burst",
                param,
                start,
                start + length - 1,
                var_mult,
            )

        # 6. Communication gaps (missing NaN values)
        for _ in range(cfg.comm_gaps_per_station):
            length = int(rng.integers(2, 12)) * steps_per_hour
            start = _pick_free_span(rng, occupied, length)
            if start is None:
                continue
            span_idx = idx[start : start + length]
            faulty_df.loc[span_idx, list(params)] = np.nan
            _record(FaultClass.COMM_GAP, "gap", "packet", start, start + length - 1, float(length))

        # 7. Corrupt packets: -999, unit mix-ups (°C->°F, hPa->Pa), duplicate, out-of-order
        for ci in range(cfg.corrupt_per_station):
            length = int(rng.integers(1, 3))
            start = _pick_free_span(rng, occupied, length)
            if start is None:
                continue
            span_idx = idx[start : start + length]
            mode = ci % 4
            if mode == 0:
                faulty_df.loc[span_idx, ParameterName.T_C.value] = -999.0
                _record(
                    FaultClass.CORRUPT,
                    "sentinel_minus_999",
                    ParameterName.T_C.value,
                    start,
                    start + length - 1,
                    -999.0,
                )
            elif mode == 1:
                vals = faulty_df.loc[span_idx, ParameterName.T_C.value].to_numpy(dtype=np.float64)
                faulty_df.loc[span_idx, ParameterName.T_C.value] = [c_to_f(float(v)) for v in vals]
                _record(
                    FaultClass.CORRUPT,
                    "unit_mixup_c_to_f",
                    ParameterName.T_C.value,
                    start,
                    start + length - 1,
                )
            elif mode == 2:
                vals = faulty_df.loc[span_idx, ParameterName.P_HPA.value].to_numpy(dtype=np.float64)
                faulty_df.loc[span_idx, ParameterName.P_HPA.value] = vals * 100.0
                _record(
                    FaultClass.CORRUPT,
                    "unit_mixup_hpa_to_pa",
                    ParameterName.P_HPA.value,
                    start,
                    start + length - 1,
                )
            else:
                ts_val = pd.Timestamp(faulty_df.loc[idx[start], "ts"]).to_pydatetime()
                packet_anomalies.append(
                    PacketAnomaly(
                        station_id=str(station_id),
                        ts=ts_val,
                        subtype="duplicate",
                        fault_class=FaultClass.CORRUPT,
                        raw_payload={
                            "t_c": float(faulty_df.loc[idx[start], "t_c"]),
                            "p_hpa": float(faulty_df.loc[idx[start], "p_hpa"]),
                            "rh_pct": float(faulty_df.loc[idx[start], "rh_pct"]),
                        },
                    )
                )
                packet_anomalies.append(
                    PacketAnomaly(
                        station_id=str(station_id),
                        ts=ts_val,
                        subtype="out_of_order",
                        fault_class=FaultClass.CORRUPT,
                        raw_payload={"offset_steps": -2},
                    )
                )
                _record(
                    FaultClass.CORRUPT,
                    "packet_duplicate_or_ooo",
                    "packet",
                    start,
                    start,
                )

    return InjectedDataset(
        clean_df=immutable_clean,
        faulty_df=faulty_df,
        events=events,
        packet_anomalies=packet_anomalies,
    )
