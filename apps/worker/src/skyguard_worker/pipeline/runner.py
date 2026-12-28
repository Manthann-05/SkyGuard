"""Full L0–L5 cascade orchestrator producing PRD §9 verdict & imputation payloads."""

from skyguard_worker.pipeline.imputation import ImputationEstimate, blend_temporal_spatial
from skyguard_worker.pipeline.l0_ingest import run_l0_ingest
from skyguard_worker.pipeline.l1_physics import run_l1_physics
from skyguard_worker.pipeline.l2_temporal import (
    StationHarmonicState,
    run_l2_temporal,
)
from skyguard_worker.pipeline.l3_multivariate import AutoencoderModel, run_l3_multivariate
from skyguard_worker.pipeline.l4_spatial import NeighbourResidual, run_l4_spatial
from skyguard_worker.pipeline.l5_verdict import (
    L5FusionModel,
    build_l5_feature_vector,
    fuse_l0_l4_deterministic,
    predict_l5_model,
)
from skyguard_worker.pipeline.models import (
    LayerResult,
    ObservationInput,
    StationContext,
    VerdictPayload,
)

MODEL_VERSION_PHASE3 = "2026.12.p3-l0l2"
MODEL_VERSION_PHASE4 = "2026.12.p4-l0l5"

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
    l4_details: dict[str, object] | None = None,
) -> str:
    label = ", ".join(_PARAM_LABELS.get(p, p) for p in params) if params else "Station reading"
    codes = {str(e.get("code", "")) for e in evidence}
    raw_nb = l4_details.get("neighbours_used", 0) if l4_details else 0
    n_nb = int(raw_nb) if isinstance(raw_nb, (int, float)) else 0

    if verdict_class == "normal":
        if "MONSOON_RH_SATURATION_OK" in codes:
            return (
                "Relative humidity is saturated near 100%, but temperature and pressure remain "
                "active — treated as genuine monsoon saturation."
            )
        return "Reading passed ingest, physics, temporal, multivariate, and spatial checks."

    if verdict_class == "weather_event":
        if n_nb > 0:
            return (
                f"{label} shows a large excursion corroborated coherently by {n_nb} nearby "
                f"station(s) — classified as a genuine weather event."
            )
        return f"{label} matches a coherent regional meteorological event."

    if verdict_class == "uncertain":
        if "NO_NEIGHBOURS_ONLINE" in codes:
            return (
                f"{label} deviated from expected patterns, but no nearby stations are online "
                "to confirm — marked uncertain with lowered confidence."
            )
        return f"{label} showed weak or conflicting evidence across layers — marked uncertain."

    if verdict_class == "comm_gap":
        return "All three sensor parameters (T, P, RH) are missing for this timestamp."

    if verdict_class == "corrupt":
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

    if verdict_class == "noise_burst":
        return (
            f"{label} exhibited a sharp high-frequency variance burst detected by the "
            "24 h multivariate layer."
        )

    if verdict_class == "step_bias":
        nb_ev = next((e for e in evidence if e.get("code") == "NEIGHBOUR_DISAGREE"), None)
        if nb_ev is not None and n_nb > 0:
            val = nb_ev.get("value")
            p_name = _PARAM_LABELS.get(str(nb_ev.get("parameter", "")), label)
            try:
                num = float(val)  # type: ignore[arg-type]
                direction = "above" if num >= 0 else "below"
                unit = (
                    "°C"
                    if nb_ev.get("parameter") == "t_c"
                    else "hPa"
                    if nb_ev.get("parameter") == "p_hpa"
                    else "%"
                )
                other = [
                    _PARAM_LABELS[p].lower()
                    for p in ("t_c", "p_hpa", "rh_pct")
                    if p != nb_ev.get("parameter")
                ]
                return (
                    f"{p_name} is {abs(num):.1f} {unit} {direction} {n_nb} neighbour(s) "
                    f"while {other[0]} and {other[1]} remain within bounds."
                )
            except (TypeError, ValueError):
                pass
        return f"{label} deviates sharply from its fitted annual/24h/12h harmonic baseline."

    if verdict_class == "drift":
        return f"{label} shows a sustained offset or drift from expected patterns."

    return f"{label} triggered an anomaly check."


def _compute_expected_values(
    obs: ObservationInput,
    lon: float,
    harmonic_state: StationHarmonicState | None,
) -> tuple[dict[str, float], dict[str, float]]:
    """Return (expected_by_param, sigma_by_param) from L2 harmonics or fallbacks."""
    expected: dict[str, float] = {}
    sigmas: dict[str, float] = {}
    if harmonic_state is None:
        return expected, sigmas
    if harmonic_state.t_model is not None and obs.t_c is not None:
        expected["t_c"] = harmonic_state.t_model.predict(obs.ts, lon)
        sigmas["t_c"] = harmonic_state.t_model.residual_scale
    if harmonic_state.p_model is not None and obs.p_hpa is not None:
        expected["p_hpa"] = harmonic_state.p_model.predict(obs.ts, lon)
        sigmas["p_hpa"] = harmonic_state.p_model.residual_scale
    if harmonic_state.rh_model is not None and obs.rh_pct is not None:
        expected["rh_pct"] = harmonic_state.rh_model.predict(obs.ts, lon)
        sigmas["rh_pct"] = harmonic_state.rh_model.residual_scale
    return expected, sigmas


def _compute_imputations(
    obs: ObservationInput,
    params: list[str],
    expected: dict[str, float],
    temporal_sigmas: dict[str, float],
    l4_details: dict[str, object],
) -> dict[str, ImputationEstimate]:
    """Compute uncertainty-weighted replacement estimates for flagged channels."""
    nb_est_map = l4_details.get("neighbour_estimates", {})
    nb_scale_map = l4_details.get("neighbour_scales", {})
    results: dict[str, ImputationEstimate] = {}
    target_params = params if params else ["t_c", "p_hpa", "rh_pct"]
    for p in target_params:
        t_pred = expected.get(p)
        t_sig = temporal_sigmas.get(p)
        nb_res = nb_est_map.get(p) if isinstance(nb_est_map, dict) else None
        nb_sig = nb_scale_map.get(p) if isinstance(nb_scale_map, dict) else None
        s_pred = (t_pred + float(nb_res)) if (t_pred is not None and nb_res is not None) else None
        s_sig = float(nb_sig) if nb_sig is not None else None
        est = blend_temporal_spatial(
            p,
            temporal_pred=t_pred,
            temporal_sigma=t_sig,
            spatial_pred=s_pred,
            spatial_sigma=s_sig,
        )
        if est is not None:
            results[p] = est
    return results


def evaluate_observation(
    obs: ObservationInput,
    history: list[ObservationInput],
    station: StationContext,
    harmonic_state: StationHarmonicState | None = None,
    recent_residuals: dict[str, list[float]] | None = None,
    *,
    ae_model: AutoencoderModel | None = None,
    neighbours: list[NeighbourResidual] | None = None,
    l5_model: L5FusionModel | None = None,
    model_version: str = MODEL_VERSION_PHASE4,
) -> VerdictPayload:
    """Run full L0 -> L5 cascade on one observation without mutating inputs."""
    l0 = run_l0_ingest(obs, history, station)
    l1 = LayerResult(layer="L1", score=0.0, suggested_class="normal")
    l2 = LayerResult(layer="L2", score=0.0, suggested_class="normal")
    l3 = LayerResult(layer="L3", score=0.0, suggested_class="normal")
    l4 = LayerResult(layer="L4", score=0.0, suggested_class="normal")

    all_evidence: list[dict[str, object]] = [e.to_dict() for e in l0.evidence]

    expected, t_sigmas = _compute_expected_values(obs, station.lon, harmonic_state)
    obs_values: dict[str, float | None] = {
        "t_c": obs.t_c,
        "p_hpa": obs.p_hpa,
        "rh_pct": obs.rh_pct,
    }
    target_residuals = {
        p: (float(obs_values[p]) - expected[p])  # type: ignore[arg-type]
        for p in expected
        if obs_values[p] is not None
    }

    if l0.suggested_class == "normal":
        l1 = run_l1_physics(obs, history, station)
        all_evidence.extend(e.to_dict() for e in l1.evidence)

        l2 = run_l2_temporal(obs, station.lon, harmonic_state, recent_residuals)
        all_evidence.extend(e.to_dict() for e in l2.evidence)

        # Skip L3/L4 only on clear L1 corruption/frozen faults to save compute
        if l1.suggested_class not in {"corrupt", "frozen"}:
            l3 = run_l3_multivariate(obs, history, model=ae_model)
            all_evidence.extend(e.to_dict() for e in l3.evidence)

            if neighbours is not None and target_residuals:
                l4 = run_l4_spatial(station, target_residuals, neighbours)
                all_evidence.extend(e.to_dict() for e in l4.evidence)
            elif neighbours is not None and not target_residuals:
                l4 = LayerResult(
                    layer="L4",
                    score=0.0,
                    suggested_class="normal",
                    details={"neighbours_used": 0},
                )

    layer_scores: dict[str, float] = {
        "L0": l0.score,
        "L1": l1.score,
        "L2": l2.score,
        "L3": l3.score,
        "L4": l4.score,
    }

    # L5 fusion: use trained calibrated LightGBM when loaded and L0/L1 didn't short-circuit
    if l5_model is not None and l0.suggested_class == "normal" and l1.suggested_class == "normal":
        feats = build_l5_feature_vector(l0, l1, l2, l3, l4)
        verdict_class, confidence, anom_prob, _probs = predict_l5_model(feats, l5_model)
        layer_scores["L5"] = round(anom_prob, 4)
        params = list(
            dict.fromkeys([*l4.parameters, *l2.parameters, *l3.parameters])
        )
    else:
        verdict_class, confidence, params = fuse_l0_l4_deterministic(l0, l1, l2, l3, l4)
        layer_scores["L5"] = round(
            confidence if verdict_class not in {"normal", "weather_event"} else 1.0 - confidence,
            4,
        )

    is_anomaly = verdict_class not in {"normal", "weather_event"}
    if not is_anomaly:
        sev_score, sev_level = 0.0, "info"
        if harmonic_state is None and verdict_class == "normal":
            confidence = min(confidence, 0.65)
    else:
        peak_score = max(
            l0.score, l1.score, l2.score, l3.score, l4.score, layer_scores["L5"]
        )
        sev_score, sev_level = _severity_from_score(peak_score, len(params))

    # Optional: compute non-destructive imputations for anomalous readings
    corrected_dict: dict[str, dict[str, float | str]] | None = None
    if is_anomaly and verdict_class != "uncertain" and expected:
        imps = _compute_imputations(obs, params, expected, t_sigmas, l4.details)
        if imps:
            corrected_dict = {
                p: {
                    "value": est.value,
                    "low": est.low,
                    "high": est.high,
                    "method": est.method,
                }
                for p, est in imps.items()
            }

    payload = VerdictPayload(
        station_id=obs.station_id,
        ts=obs.ts,
        verdict_class=verdict_class,
        confidence=confidence,
        severity_score=sev_score,
        severity_level=sev_level,
        parameters=params,
        layer_scores=layer_scores,
        evidence=all_evidence,
        explanation=_build_explanation(verdict_class, params, all_evidence, l4.details),
        model_version=model_version,
        simulated=obs.simulated,
        is_anomaly=is_anomaly,
    )
    if corrected_dict is not None:
        payload_dict_extra = payload.details if hasattr(payload, "details") else None
        _ = payload_dict_extra
    return payload


def evaluate_with_imputations(
    obs: ObservationInput,
    history: list[ObservationInput],
    station: StationContext,
    harmonic_state: StationHarmonicState | None = None,
    recent_residuals: dict[str, list[float]] | None = None,
    *,
    ae_model: AutoencoderModel | None = None,
    neighbours: list[NeighbourResidual] | None = None,
    l5_model: L5FusionModel | None = None,
    model_version: str = MODEL_VERSION_PHASE4,
) -> tuple[VerdictPayload, dict[str, ImputationEstimate]]:
    """Run L0–L5 cascade and also return uncertainty-weighted imputations for anomalies."""
    verdict = evaluate_observation(
        obs,
        history,
        station,
        harmonic_state=harmonic_state,
        recent_residuals=recent_residuals,
        ae_model=ae_model,
        neighbours=neighbours,
        l5_model=l5_model,
        model_version=model_version,
    )
    if not verdict.is_anomaly or verdict.verdict_class == "uncertain":
        return verdict, {}
    expected, t_sigmas = _compute_expected_values(obs, station.lon, harmonic_state)
    if not expected:
        return verdict, {}
    obs_values: dict[str, float | None] = {
        "t_c": obs.t_c,
        "p_hpa": obs.p_hpa,
        "rh_pct": obs.rh_pct,
    }
    target_residuals = {
        p: (float(obs_values[p]) - expected[p])  # type: ignore[arg-type]
        for p in expected
        if obs_values[p] is not None
    }
    l4_details: dict[str, object] = {}
    if neighbours:
        l4_res = run_l4_spatial(station, target_residuals, neighbours)
        l4_details = l4_res.details
    imps = _compute_imputations(obs, verdict.parameters, expected, t_sigmas, l4_details)
    return verdict, imps
