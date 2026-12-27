"""Phase 3 L0–L2 cascade orchestrator producing PRD §9 verdict payloads."""

from skyguard_worker.pipeline.l0_ingest import run_l0_ingest
from skyguard_worker.pipeline.l1_physics import run_l1_physics
from skyguard_worker.pipeline.l2_temporal import (
    StationHarmonicState,
    run_l2_temporal,
)
from skyguard_worker.pipeline.models import (
    LayerResult,
    ObservationInput,
    StationContext,
    VerdictPayload,
)

MODEL_VERSION_PHASE3 = "2026.12.p3-l0l2"

_PARAM_LABELS: dict[str, str] = {
    "t_c": "Temperature",
    "p_hpa": "Pressure",
    "rh_pct": "Relative humidity",
}


def _severity_from_score(score: float, n_params: int) -> tuple[float, str]:
    mult = 1.0 + 0.25 * max(0, n_params - 1)
    sev_score = round(min(10.0, max(0.0, score * 6.0 * mult)), 3)
    if sev_score >= 5.0:
        return sev_score, "critical"
    if sev_score >= 2.5:
        return sev_score, "warning"
    return sev_score, "info"


def _build_explanation(
    verdict_class: str,
    params: list[str],
    evidence: list[dict[str, object]],
) -> str:
    label = (
        ", ".join(_PARAM_LABELS.get(p, p) for p in params) if params else "Station reading"
    )
    if verdict_class == "normal":
        if any(e.get("code") == "MONSOON_RH_SATURATION_OK" for e in evidence):
            return (
                "Relative humidity is saturated near 100%, but temperature and pressure remain "
                "active — treated as genuine monsoon saturation."
            )
        return "Reading passed ingest, physics, and temporal harmonic checks."
    if verdict_class == "comm_gap":
        return "All three sensor parameters (T, P, RH) are missing for this timestamp."
    if verdict_class == "corrupt":
        codes = {str(e.get("code", "")) for e in evidence}
        if "DUPLICATE_PACKET" in codes:
            return "Duplicate packet detected for an existing station timestamp and quarantined."
        if "OUT_OF_ORDER_PACKET" in codes:
            return "Observation arrived out of chronological order and was quarantined."
        if "UNIT_MIXUP_PA_VS_HPA" in codes:
            return "Pressure appears reported in Pa instead of hPa."
        if "UNIT_MIXUP_F_VS_C" in codes:
            return "Temperature appears reported in °F instead of °C."
        if "DEW_POINT_EXCEEDS_TEMP" in codes:
            return "Computed dew point exceeds air temperature, violating physical sanity."
        return f"{label} failed integrity or physical range bounds."
    if verdict_class == "frozen":
        return f"{label} held constant beyond the station's resolution-aware persistence limit."
    if verdict_class == "spike":
        return f"{label} jumped sharply beyond expected physical or temporal limits."
    if verdict_class == "step_bias":
        return f"{label} deviates sharply from its fitted annual/24h/12h harmonic baseline."
    if verdict_class == "drift":
        return f"{label} shows a sustained offset from its expected harmonic pattern."
    return f"{label} triggered an anomaly check."


def evaluate_observation(
    obs: ObservationInput,
    history: list[ObservationInput],
    station: StationContext,
    harmonic_state: StationHarmonicState | None = None,
    recent_residuals: dict[str, list[float]] | None = None,
    *,
    model_version: str = MODEL_VERSION_PHASE3,
) -> VerdictPayload:
    """Run L0 -> L1 -> L2 cascade on a single observation without mutating inputs."""
    l0 = run_l0_ingest(obs, history, station)
    layer_scores: dict[str, float] = {"L0": l0.score, "L1": 0.0, "L2": 0.0}
    all_evidence: list[dict[str, object]] = [e.to_dict() for e in l0.evidence]

    chosen: LayerResult = l0
    if l0.suggested_class == "normal":
        l1 = run_l1_physics(obs, history, station)
        layer_scores["L1"] = l1.score
        all_evidence.extend(e.to_dict() for e in l1.evidence)
        chosen = l1

        if l1.suggested_class == "normal":
            l2 = run_l2_temporal(obs, station.lon, harmonic_state, recent_residuals)
            layer_scores["L2"] = l2.score
            all_evidence.extend(e.to_dict() for e in l2.evidence)
            chosen = l2

    verdict_class = chosen.suggested_class
    is_anomaly = verdict_class not in {"normal", "weather_event"}
    params = list(chosen.parameters)

    if not is_anomaly:
        confidence = 0.85 if harmonic_state is not None else 0.65
        sev_score, sev_level = 0.0, "info"
    else:
        base_conf = min(0.99, max(0.50, chosen.score))
        # Lower confidence modestly when L2 had no fitted history yet
        if harmonic_state is None and chosen.layer == "L2":
            base_conf = min(base_conf, 0.55)
        confidence = base_conf
        sev_score, sev_level = _severity_from_score(chosen.score, len(params))

    return VerdictPayload(
        station_id=obs.station_id,
        ts=obs.ts,
        verdict_class=verdict_class,
        confidence=confidence,
        severity_score=sev_score,
        severity_level=sev_level,
        parameters=params,
        layer_scores=layer_scores,
        evidence=all_evidence,
        explanation=_build_explanation(verdict_class, params, all_evidence),
        model_version=model_version,
        simulated=obs.simulated,
        is_anomaly=is_anomaly,
    )
