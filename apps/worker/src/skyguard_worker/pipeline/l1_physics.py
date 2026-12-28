"""L1 Physics check: gross range, dew point sanity, rate-of-change, resolution-aware persistence.

Domain rules (PRD §4):
- Dew point formula guards 0 < rh_pct <= 100 before ln(rh_pct / 100).
- RH stuck near 95–100% during monsoon saturation is NOT frozen when T and P are still moving.
- Persistence limits scale with station sensor resolution.
"""

import math

from skyguard_worker.pipeline.models import (
    EvidenceRecord,
    LayerResult,
    ObservationInput,
    StationContext,
)

_MAGNUS_A = 17.625
_MAGNUS_B = 243.04

MIN_TEMP_C = -50.0
MAX_TEMP_C = 60.0
MIN_SEA_LEVEL_P_HPA = 870.0
MAX_PRESSURE_HPA = 1085.0
MIN_RH_PCT = 0.0
MAX_RH_PCT = 100.0


def expected_station_pressure_hpa(elevation_m: float, sea_level_hpa: float = 1013.25) -> float:
    clamped = max(-500.0, min(9000.0, elevation_m))
    return float(sea_level_hpa * ((1.0 - 2.25577e-5 * clamped) ** 5.25588))


def dew_point_c(t_c: float, rh_pct: float) -> float | None:
    if not (math.isfinite(t_c) and math.isfinite(rh_pct)):
        return None
    if rh_pct <= 0.0 or rh_pct > 100.0:
        return None
    denom_t = _MAGNUS_B + t_c
    if denom_t <= 0.0:
        return None
    gamma = math.log(rh_pct / 100.0) + (_MAGNUS_A * t_c) / denom_t
    denom_g = _MAGNUS_A - gamma
    if abs(denom_g) < 1e-6:
        return None
    return (_MAGNUS_B * gamma) / denom_g


def _count_flat_run(values: list[float], resolution: float) -> int:
    """Count trailing consecutive values equal within half the sensor resolution."""
    if not values:
        return 0
    latest = values[-1]
    eps = max(resolution * 0.5, 1e-6)
    run = 1
    for prev in reversed(values[:-1]):
        if abs(prev - latest) <= eps:
            run += 1
        else:
            break
    return run


def run_l1_physics(
    obs: ObservationInput,
    history: list[ObservationInput],
    station: StationContext,
    *,
    min_frozen_hours: float = 3.0,
) -> LayerResult:
    """Execute deterministic physics & sensor-sanity checks."""
    evidence: list[EvidenceRecord] = []
    bad_params: list[str] = []

    # 1. Gross range checks (elevation-aware for station pressure)
    if obs.t_c is not None and not (MIN_TEMP_C <= obs.t_c <= MAX_TEMP_C):
        bad_params.append("t_c")
        evidence.append(
            EvidenceRecord(
                layer="L1",
                code="RANGE_TEMP_OOB",
                value=round(obs.t_c, 2),
                parameter="t_c",
            )
        )

    if obs.p_hpa is not None:
        if obs.pressure_type == "sea_level":
            p_lo, p_hi = MIN_SEA_LEVEL_P_HPA, MAX_PRESSURE_HPA
        else:
            expected_p = expected_station_pressure_hpa(station.elevation_m)
            # Wide cyclonic margin around station elevation standard pressure
            p_lo, p_hi = max(450.0, expected_p - 120.0), min(1090.0, expected_p + 70.0)
        if not (p_lo <= obs.p_hpa <= p_hi):
            bad_params.append("p_hpa")
            evidence.append(
                EvidenceRecord(
                    layer="L1",
                    code="RANGE_PRESSURE_OOB",
                    value=round(obs.p_hpa, 2),
                    parameter="p_hpa",
                )
            )

    if obs.rh_pct is not None and not (MIN_RH_PCT <= obs.rh_pct <= MAX_RH_PCT):
        bad_params.append("rh_pct")
        evidence.append(
            EvidenceRecord(
                layer="L1",
                code="RANGE_RH_OOB",
                value=round(obs.rh_pct, 2),
                parameter="rh_pct",
            )
        )

    if bad_params:
        return LayerResult(
            layer="L1",
            score=1.0,
            suggested_class="corrupt",
            parameters=tuple(bad_params),
            evidence=tuple(evidence),
        )

    # 2. Dew point sanity check (guarded against RH <= 0)
    if obs.t_c is not None and obs.rh_pct is not None:
        td = dew_point_c(obs.t_c, obs.rh_pct)
        if td is None and obs.rh_pct <= 0.0:
            evidence.append(
                EvidenceRecord(
                    layer="L1",
                    code="RH_ZERO_OR_INVALID",
                    value=round(obs.rh_pct, 2),
                    parameter="rh_pct",
                )
            )
            return LayerResult(
                layer="L1",
                score=0.95,
                suggested_class="corrupt",
                parameters=("rh_pct",),
                evidence=tuple(evidence),
            )
        if td is not None and td > obs.t_c + 0.5:
            evidence.append(
                EvidenceRecord(
                    layer="L1",
                    code="DEW_POINT_EXCEEDS_TEMP",
                    value=round(td - obs.t_c, 2),
                    parameter="rh_pct",
                )
            )
            return LayerResult(
                layer="L1",
                score=0.9,
                suggested_class="corrupt",
                parameters=("t_c", "rh_pct"),
                evidence=tuple(evidence),
            )

    # 3. Rate-of-change spike checks (scaled by actual elapsed hours)
    if history:
        prev = history[-1]
        dt_h = max((obs.ts - prev.ts).total_seconds() / 3600.0, 1e-3)
        # Allow slightly larger jumps when gap > 1h (capped at 6h scaling)
        scale = min(max(dt_h, 0.25), 6.0)
        roc_limits: list[tuple[str, float | None, float | None, float, str]] = [
            ("t_c", obs.t_c, prev.t_c, 6.0 * (scale**0.6), "ROC_TEMP_SPIKE"),
            ("p_hpa", obs.p_hpa, prev.p_hpa, 6.5 * (scale**0.65), "ROC_PRESSURE_SPIKE"),
            ("rh_pct", obs.rh_pct, prev.rh_pct, 28.0 * (scale**0.6), "ROC_RH_SPIKE"),
        ]
        spike_params: list[str] = []
        max_ratio = 0.0
        for p_name, cur_v, prev_v, limit, code in roc_limits:
            if cur_v is None or prev_v is None:
                continue
            diff = abs(cur_v - prev_v)
            if diff > limit:
                spike_params.append(p_name)
                ratio = diff / limit
                max_ratio = max(max_ratio, ratio)
                evidence.append(
                    EvidenceRecord(
                        layer="L1",
                        code=code,
                        value=round(diff, 2),
                        parameter=p_name,
                    )
                )
        if spike_params:
            score = min(1.0, 0.72 + 0.14 * (max_ratio - 1.0))
            return LayerResult(
                layer="L1",
                score=score,
                suggested_class="spike",
                parameters=tuple(spike_params),
                evidence=tuple(evidence),
            )

    # 4. Resolution-aware persistence / frozen sensor check WITH monsoon RH saturation guard
    steps_needed = max(3, round((min_frozen_hours * 3600.0) / max(station.cadence_s, 1)))
    window = [*history[-(steps_needed + 2) :], obs]
    if len(window) >= steps_needed:
        t_vals = [w.t_c for w in window if w.t_c is not None]
        p_vals = [w.p_hpa for w in window if w.p_hpa is not None]
        rh_vals = [w.rh_pct for w in window if w.rh_pct is not None]

        t_run = _count_flat_run(t_vals, station.resolution_t_c) if obs.t_c is not None else 0
        p_run = _count_flat_run(p_vals, station.resolution_p_hpa) if obs.p_hpa is not None else 0
        rh_run = (
            _count_flat_run(rh_vals, station.resolution_rh_pct) if obs.rh_pct is not None else 0
        )

        frozen_params: list[str] = []
        if t_run >= steps_needed:
            frozen_params.append("t_c")
            evidence.append(
                EvidenceRecord(layer="L1", code="FROZEN_RUN", value=t_run, parameter="t_c")
            )
        if p_run >= steps_needed:
            frozen_params.append("p_hpa")
            evidence.append(
                EvidenceRecord(layer="L1", code="FROZEN_RUN", value=p_run, parameter="p_hpa")
            )
        if rh_run >= steps_needed and obs.rh_pct is not None:
            # Domain rule: RH pinned near 95–100% (monsoon saturation) OR near 5% (arid floor)
            # is NOT a frozen sensor if temperature or pressure are still moving normally.
            is_saturated = obs.rh_pct >= 94.5 or obs.rh_pct <= 6.0
            t_moving = (
                t_run < max(2, steps_needed - 1)
                and len(t_vals) >= 2
                and (
                    max(t_vals[-steps_needed:]) - min(t_vals[-steps_needed:])
                    > station.resolution_t_c * 2
                )
            )
            p_moving = (
                p_run < max(2, steps_needed - 1)
                and len(p_vals) >= 2
                and (
                    max(p_vals[-steps_needed:]) - min(p_vals[-steps_needed:])
                    > station.resolution_p_hpa * 2
                )
            )
            if is_saturated and (t_moving or p_moving):
                code = (
                    "MONSOON_RH_SATURATION_OK"
                    if obs.rh_pct >= 94.5
                    else "ARID_RH_FLOOR_OK"
                )
                evidence.append(
                    EvidenceRecord(
                        layer="L1",
                        code=code,
                        value=round(obs.rh_pct, 1),
                        parameter="rh_pct",
                    )
                )
            else:
                frozen_params.append("rh_pct")
                evidence.append(
                    EvidenceRecord(layer="L1", code="FROZEN_RUN", value=rh_run, parameter="rh_pct")
                )

        if frozen_params:
            return LayerResult(
                layer="L1",
                score=0.92,
                suggested_class="frozen",
                parameters=tuple(frozen_params),
                evidence=tuple(evidence),
            )

    return LayerResult(
        layer="L1",
        score=0.0,
        suggested_class="normal",
        parameters=(),
        evidence=tuple(evidence),
    )
