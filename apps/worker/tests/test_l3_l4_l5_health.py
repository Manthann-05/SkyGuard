"""Unit tests for Phase 4 L3 autoencoder, L4 spatial, L5 fusion, health CUSUM & imputation."""

import math
from datetime import UTC, datetime, timedelta

from skyguard_worker.pipeline.health import compute_cusum_drift, evaluate_sensor_health
from skyguard_worker.pipeline.imputation import blend_temporal_spatial
from skyguard_worker.pipeline.l3_multivariate import (
    AutoencoderModel,
    Conv1DWeights,
    reconstruct_window,
    run_l3_multivariate,
)
from skyguard_worker.pipeline.l4_spatial import NeighbourResidual, haversine_km, run_l4_spatial
from skyguard_worker.pipeline.l5_verdict import (
    L5_CLASSES,
    L5_FEATURE_NAMES,
    L5FusionModel,
    fuse_l0_l4_deterministic,
)
from skyguard_worker.pipeline.models import LayerResult, ObservationInput, StationContext
from skyguard_worker.pipeline.runner import evaluate_observation, evaluate_with_imputations


def _delhi() -> StationContext:
    return StationContext(
        station_id="IND-DEL-MUNG",
        lat=28.798,
        lon=77.019,
        elevation_m=215.0,
        cadence_s=3600,
    )


def _zero_conv(out_c: int, in_c: int, k: int = 3) -> Conv1DWeights:
    return Conv1DWeights(
        weight=tuple(
            tuple(tuple(0.0 for _ in range(k)) for _ in range(in_c)) for _ in range(out_c)
        ),
        bias=tuple(0.0 for _ in range(out_c)),
    )


def _constant_l5_model(predicted_class: str) -> L5FusionModel:
    predicted_index = L5_CLASSES.index(predicted_class)
    return L5FusionModel(
        classes=L5_CLASSES,
        feature_names=L5_FEATURE_NAMES,
        trees=[
            {"tree_structure": {"leaf_value": 2.0 if i == predicted_index else 0.0}}
            for i in range(len(L5_CLASSES))
        ],
        num_class=len(L5_CLASSES),
        isotonic_x=(0.0, 1.0),
        isotonic_y=(0.0, 1.0),
        conformal_threshold=0.0,
    )


def test_l3_autoencoder_forward_and_noise_burst() -> None:
    model = AutoencoderModel(
        means=(30.0, 990.0, 50.0),
        stds=(5.0, 5.0, 15.0),
        conv1=_zero_conv(8, 3),
        conv2=_zero_conv(4, 8),
        conv3=_zero_conv(8, 4),
        conv4=_zero_conv(3, 8),
        err_threshold=0.5,
        channel_thresholds=(0.8, 0.8, 0.8),
    )
    assert model.parameter_count() == 359
    t0 = datetime(2024, 5, 29, 0, 0, tzinfo=UTC)
    hist = [
        ObservationInput(
            station_id="IND-DEL-MUNG",
            ts=t0 + timedelta(hours=h),
            t_c=30.0 + (8.0 if h % 2 == 0 and h >= 16 else -8.0 if h >= 16 else 0.0),
            p_hpa=990.0,
            rh_pct=50.0,
        )
        for h in range(23)
    ]
    obs = ObservationInput(
        station_id="IND-DEL-MUNG",
        ts=t0 + timedelta(hours=23),
        t_c=38.0,
        p_hpa=990.0,
        rh_pct=50.0,
    )
    norm_in, recon = reconstruct_window([(30.0, 990.0, 50.0)] * 24, model)
    assert len(norm_in) == 24 and len(recon) == 24
    res = run_l3_multivariate(obs, hist, model=model)
    assert res.suggested_class == "noise_burst"
    assert "t_c" in res.parameters


def test_l4_distinguishes_mungeshpur_bias_from_coherent_heatwave() -> None:
    st = _delhi()
    assert 15.0 < haversine_km(28.798, 77.019, 28.5844, 77.2058) < 40.0

    # Mungeshpur case: neighbours all +4 °C (real heatwave), target is +8.5 °C (+4.5 °C fault!)
    neighbours_bias = [
        NeighbourResidual("IND-DEL-SAFD", 28.5844, 77.2058, 216.0, {"t_c": 4.0, "p_hpa": -1.5}),
        NeighbourResidual("IND-DEL-PALM", 28.5665, 77.1031, 233.0, {"t_c": 3.8, "p_hpa": -1.4}),
        NeighbourResidual("IND-HR-GUR", 28.4595, 77.0266, 217.0, {"t_c": 4.2, "p_hpa": -1.6}),
    ]
    res_bias = run_l4_spatial(st, {"t_c": 8.5, "p_hpa": -1.5}, neighbours_bias)
    assert res_bias.suggested_class == "step_bias"
    assert "t_c" in res_bias.parameters
    assert "p_hpa" not in res_bias.parameters

    # Pure coherent heatwave: target +4.1 °C matches neighbours +4.0 °C
    res_heat = run_l4_spatial(st, {"t_c": 4.1, "p_hpa": -1.5}, neighbours_bias)
    assert res_heat.suggested_class == "weather_event"

    # Zero neighbours online -> uncertain
    res_none = run_l4_spatial(st, {"t_c": 5.0}, [])
    assert res_none.suggested_class == "uncertain"
    assert res_none.details["neighbours_used"] == 0


def test_l5_deterministic_fusion_weather_event_and_offline_uncertainty() -> None:
    l0 = LayerResult("L0", 0.0, "normal")
    l1 = LayerResult("L1", 0.0, "normal")
    l2 = LayerResult("L2", 0.8, "step_bias", ("t_c",))
    l3 = LayerResult("L3", 0.0, "normal")
    l4_weather = LayerResult("L4", 0.78, "weather_event", ("t_c",), details={"neighbours_used": 3})
    cls_w, _conf_w, _p_w = fuse_l0_l4_deterministic(l0, l1, l2, l3, l4_weather)
    assert cls_w == "weather_event"

    l4_offline = LayerResult("L4", 0.0, "uncertain", (), details={"neighbours_used": 0})
    cls_u, conf_u, _p_u = fuse_l0_l4_deterministic(l0, l1, l2, l3, l4_offline)
    assert cls_u == "uncertain"
    assert conf_u < 0.6


def test_l5_waits_for_a_complete_l3_window_before_fusing() -> None:
    st = _delhi()
    model = _constant_l5_model("spike")
    t0 = datetime(2026, 12, 29, 0, 0, tzinfo=UTC)
    cold_start = ObservationInput("IND-DEL-MUNG", t0, 25.0, 990.0, 55.0, simulated=True)
    cold_verdict = evaluate_observation(cold_start, [], st, l5_model=model)
    assert cold_verdict.verdict_class == "normal"
    assert cold_verdict.is_anomaly is False

    history = []
    for hour in range(23):
        local_hour = hour + st.lon / 15.0
        t_c = 25.0 + 4.0 * math.sin(2.0 * math.pi * (local_hour - 8.5) / 24.0)
        p_hpa = 990.0 + 1.5 * math.cos(2.0 * math.pi * (local_hour - 10.0) / 12.0)
        rh_pct = 55.0 - 2.2 * (t_c - 25.0)
        history.append(
            ObservationInput(
                "IND-DEL-MUNG",
                t0 + timedelta(hours=hour),
                t_c,
                p_hpa,
                rh_pct,
                simulated=True,
            )
        )
    hour = 23
    local_hour = hour + st.lon / 15.0
    t_c = 25.0 + 4.0 * math.sin(2.0 * math.pi * (local_hour - 8.5) / 24.0)
    p_hpa = 990.0 + 1.5 * math.cos(2.0 * math.pi * (local_hour - 10.0) / 12.0)
    rh_pct = 55.0 - 2.2 * (t_c - 25.0)
    window_ready = ObservationInput(
        "IND-DEL-MUNG",
        t0 + timedelta(hours=hour),
        t_c,
        p_hpa,
        rh_pct,
        simulated=True,
    )
    ready_verdict = evaluate_observation(window_ready, history, st, l5_model=model)
    assert ready_verdict.verdict_class == "spike"
    assert ready_verdict.is_anomaly is True


def test_l5_does_not_override_a_detected_l3_noise_burst() -> None:
    st = _delhi()
    model = _constant_l5_model("normal")
    t0 = datetime(2026, 12, 29, 0, 0, tzinfo=UTC)
    history = [
        ObservationInput(
            "IND-DEL-MUNG",
            t0 + timedelta(hours=hour),
            25.0 + 1.5 * (1.0 if hour % 2 else -1.0),
            990.0 + 1.5 * math.cos(2.0 * math.pi * hour / 12.0),
            55.0 + 3.0 * math.sin(2.0 * math.pi * hour / 24.0),
            simulated=True,
        )
        for hour in range(23)
    ]
    obs = ObservationInput(
        "IND-DEL-MUNG",
        t0 + timedelta(hours=23),
        25.0 + 1.5,
        990.0 + 1.5 * math.cos(2.0 * math.pi * 23 / 12.0),
        55.0 + 3.0 * math.sin(2.0 * math.pi * 23 / 24.0),
        simulated=True,
    )
    verdict = evaluate_observation(obs, history, st, l5_model=model)
    assert verdict.verdict_class == "noise_burst"
    assert verdict.layer_scores["L3"] >= 0.55


def test_cusum_detects_0_1_c_per_day_drift_within_14_days() -> None:
    # 20 days hourly, +0.1 °C/day drift with realistic small residual noise
    residuals = [0.1 * (i / 24.0) for i in range(20 * 24)]
    _sp, _sn, triggered, first_idx = compute_cusum_drift(residuals, sigma=0.6)
    assert triggered is True
    assert first_idx is not None
    assert first_idx <= 14 * 24

    health = evaluate_sensor_health(
        "IND-DEL-SAFD",
        "t_c",
        residuals,
        [False] * len(residuals),
        baseline_sigma=0.6,
    )
    assert health.drift_detected is True
    assert health.drift_rate_per_day is not None
    assert math.isclose(health.drift_rate_per_day, 0.1, abs_tol=0.01)
    assert health.days_to_oot_low is not None and health.days_to_oot_high is not None


def test_health_omits_oot_when_trend_is_flat() -> None:
    residuals = [0.05 if i % 2 == 0 else -0.05 for i in range(72)]
    health = evaluate_sensor_health("IND-DEL-SAFD", "t_c", residuals, [False] * 72)
    assert health.score >= 95.0
    assert health.drift_detected is False
    assert health.days_to_oot_low is None
    assert health.days_to_oot_high is None


def test_imputation_inverse_variance_blend_and_rh_clamp() -> None:
    est = blend_temporal_spatial(
        "t_c",
        temporal_pred=46.0,
        temporal_sigma=2.0,
        spatial_pred=48.0,
        spatial_sigma=1.0,
    )
    assert est is not None
    # Higher precision spatial estimate gets 4x weight: (46*0.25 + 48*1.0)/1.25 = 47.6
    assert math.isclose(est.value, 47.6, abs_tol=0.05)
    assert est.low < est.value < est.high
    assert est.method == "temporal_spatial_blend"

    rh_est = blend_temporal_spatial(
        "rh_pct", temporal_pred=102.0, temporal_sigma=2.0, spatial_pred=None, spatial_sigma=None
    )
    assert rh_est is not None and rh_est.value <= 100.0


def test_runner_full_cascade_and_imputation_api() -> None:
    st = _delhi()
    t0 = datetime(2024, 5, 29, 9, 0, tzinfo=UTC)
    obs = ObservationInput("IND-DEL-MUNG", t0, t_c=52.9, p_hpa=982.0, rh_pct=20.0, simulated=True)
    verdict, imps = evaluate_with_imputations(obs, [], st, neighbours=[])
    assert verdict.model_version.startswith("2026.12.p4")
    assert imps == {}
    v2 = evaluate_observation(obs, [], st)
    assert set(v2.layer_scores.keys()) == {"L0", "L1", "L2", "L3", "L4", "L5"}
