"""L4 Spatial check: distance & elevation aware neighbour robust z-score on residuals.

Domain rules (PRD §4):
- Compare anomalies from each station's OWN normal (never raw elevation-biased readings).
- A change shared coherently by neighbours points to ``weather_event``.
- A change in one station alone points to a local sensor fault (e.g. ``step_bias``).
- When all neighbours are offline, lower confidence and allow ``uncertain``.
"""

import math
import statistics
from dataclasses import dataclass

from skyguard_worker.pipeline.models import EvidenceRecord, LayerResult, StationContext

_EARTH_RADIUS_KM = 6371.0
_MIN_SCALES: dict[str, float] = {
    "t_c": 1.0,
    "p_hpa": 0.9,
    "rh_pct": 4.5,
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * _EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


@dataclass(frozen=True, slots=True)
class NeighbourResidual:
    station_id: str
    lat: float
    lon: float
    elevation_m: float
    residuals: dict[str, float]  # parameter -> (observed - station_expected)


def _weighted_median(pairs: list[tuple[float, float]]) -> float:
    """Weighted median over (value, positive_weight) pairs."""
    ordered = sorted(pairs, key=lambda x: x[0])
    total_w = sum(w for _v, w in ordered)
    if total_w <= 0.0:
        return 0.0
    cutoff = total_w * 0.5
    acc = 0.0
    for val, w in ordered:
        acc += w
        if acc >= cutoff:
            return val
    return ordered[-1][0]


def run_l4_spatial(
    station: StationContext,
    target_residuals: dict[str, float],
    neighbours: list[NeighbourResidual],
    *,
    max_distance_km: float = 600.0,
    length_scale_km: float = 200.0,
    z_fault_threshold: float = 4.0,
    weather_coherence_threshold: float = 2.8,
) -> LayerResult:
    """Compare station residuals against nearby stations weighted by distance & elevation."""
    eligible: list[tuple[NeighbourResidual, float]] = []
    for nb in neighbours:
        if nb.station_id == station.station_id:
            continue
        dist_km = haversine_km(station.lat, station.lon, nb.lat, nb.lon)
        if dist_km > max_distance_km:
            continue
        elev_diff_m = abs(station.elevation_m - nb.elevation_m)
        # Penalize both horizontal distance and large elevation gaps (e.g. hills vs plains)
        w = math.exp(-dist_km / length_scale_km) * math.exp(-elev_diff_m / 1000.0)
        if w >= 0.02:
            eligible.append((nb, w))

    if not eligible:
        return LayerResult(
            layer="L4",
            score=0.0,
            suggested_class="uncertain",
            parameters=(),
            evidence=(EvidenceRecord(layer="L4", code="NO_NEIGHBOURS_ONLINE", value=0),),
            details={
                "neighbours_used": 0,
                "max_spatial_z": 0.0,
                "coherence_score": 0.0,
                "spatial_z": {},
                "neighbour_estimates": {},
            },
        )

    evidence: list[EvidenceRecord] = []
    fault_params: list[str] = []
    weather_params: list[str] = []
    spatial_z_map: dict[str, float] = {}
    neighbour_est: dict[str, float] = {}
    neighbour_spread: dict[str, float] = {}
    max_z = 0.0
    max_coherence = 0.0

    for param, target_res in target_residuals.items():
        if not math.isfinite(target_res):
            continue
        pairs: list[tuple[float, float]] = []
        for nb, w in eligible:
            val = nb.residuals.get(param)
            if val is not None and math.isfinite(val):
                pairs.append((val, w))
        if not pairs:
            continue

        med_nb = _weighted_median(pairs)
        raw_vals = [v for v, _w in pairs]
        mad = statistics.median(abs(v - med_nb) for v in raw_vals) if len(raw_vals) >= 2 else 0.0
        min_scale = _MIN_SCALES.get(param, 1.0)
        robust_scale = max(1.4826 * mad, min_scale)

        diff = target_res - med_nb
        z = diff / robust_scale
        abs_z = abs(z)

        spatial_z_map[param] = round(z, 3)
        neighbour_est[param] = round(med_nb, 3)
        neighbour_spread[param] = round(robust_scale, 3)
        max_z = max(max_z, abs_z)

        # Check whether neighbours AND target share the same large anomaly direction
        same_sign = (target_res * med_nb) > 0.0
        shared_mag = min(abs(target_res), abs(med_nb)) / min_scale
        if same_sign and shared_mag >= weather_coherence_threshold and abs_z < z_fault_threshold:
            weather_params.append(param)
            max_coherence = max(max_coherence, shared_mag)
            evidence.append(
                EvidenceRecord(
                    layer="L4",
                    code="NEIGHBOUR_COHERENT_EVENT",
                    value=round(med_nb, 2),
                    parameter=param,
                )
            )
        elif abs_z >= z_fault_threshold:
            fault_params.append(param)
            evidence.append(
                EvidenceRecord(
                    layer="L4",
                    code="NEIGHBOUR_DISAGREE",
                    value=round(diff, 2),
                    parameter=param,
                )
            )

    details = {
        "neighbours_used": len(eligible),
        "max_spatial_z": round(max_z, 3),
        "coherence_score": round(max_coherence, 3),
        "spatial_z": spatial_z_map,
        "neighbour_estimates": neighbour_est,
        "neighbour_scales": neighbour_spread,
    }

    if fault_params:
        score = min(1.0, 0.58 + 0.10 * (max_z - z_fault_threshold))
        return LayerResult(
            layer="L4",
            score=score,
            suggested_class="step_bias",
            parameters=tuple(fault_params),
            evidence=tuple(evidence),
            details=details,
        )

    if weather_params:
        score = min(0.95, 0.45 + 0.12 * (max_coherence - weather_coherence_threshold))
        return LayerResult(
            layer="L4",
            score=score,
            suggested_class="weather_event",
            parameters=tuple(weather_params),
            evidence=tuple(evidence),
            details=details,
        )

    return LayerResult(
        layer="L4",
        score=min(0.4, max_z / max(z_fault_threshold * 2.0, 1.0)),
        suggested_class="normal",
        parameters=(),
        evidence=tuple(evidence),
        details=details,
    )
