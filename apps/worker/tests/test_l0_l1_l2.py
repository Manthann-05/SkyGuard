import math
from datetime import UTC, datetime, timedelta

from skyguard_worker.pipeline.l0_ingest import run_l0_ingest
from skyguard_worker.pipeline.l1_physics import run_l1_physics
from skyguard_worker.pipeline.l2_temporal import (
    StationHarmonicState,
    fit_harmonic_model,
    run_l2_temporal,
)
from skyguard_worker.pipeline.models import ObservationInput, StationContext
from skyguard_worker.pipeline.runner import evaluate_observation


def _station() -> StationContext:
    return StationContext(
        station_id="IND-DEL-SAFD",
        lat=28.5844,
        lon=77.2058,
        elevation_m=216.0,
        cadence_s=3600,
    )


def _obs(
    ts: datetime,
    t_c: float | None = 32.0,
    p_hpa: float | None = 985.0,
    rh_pct: float | None = 55.0,
    **kwargs: object,
) -> ObservationInput:
    return ObservationInput(
        station_id="IND-DEL-SAFD",
        ts=ts,
        t_c=t_c,
        p_hpa=p_hpa,
        rh_pct=rh_pct,
        pressure_type=str(kwargs.get("pressure_type", "station")),
        simulated=bool(kwargs.get("simulated", True)),
        is_duplicate=bool(kwargs.get("is_duplicate", False)),
        is_out_of_order=bool(kwargs.get("is_out_of_order", False)),
    )


def test_l0_catches_duplicates_ooo_gaps_sentinels_and_unit_mixups() -> None:
    st = _station()
    t0 = datetime(2024, 5, 29, 9, 0, tzinfo=UTC)
    prev = [_obs(t0 - timedelta(hours=1))]

    assert run_l0_ingest(_obs(t0, is_duplicate=True), prev, st).suggested_class == "corrupt"
    assert run_l0_ingest(_obs(t0 - timedelta(hours=2)), prev, st).suggested_class == "corrupt"
    assert run_l0_ingest(_obs(t0, is_out_of_order=True), prev, st).suggested_class == "corrupt"
    assert run_l0_ingest(_obs(t0, None, None, None), prev, st).suggested_class == "comm_gap"
    assert run_l0_ingest(_obs(t0, t_c=-999.0), prev, st).suggested_class == "corrupt"
    assert run_l0_ingest(_obs(t0, p_hpa=101325.0), prev, st).suggested_class == "corrupt"
    assert run_l0_ingest(_obs(t0, t_c=118.4), prev, st).suggested_class == "corrupt"


def test_l1_catches_spike_frozen_range_and_guards_rh_zero() -> None:
    st = _station()
    t0 = datetime(2024, 5, 29, 9, 0, tzinfo=UTC)
    prev = [_obs(t0 - timedelta(hours=1), t_c=34.0, p_hpa=985.0, rh_pct=48.0)]

    assert run_l1_physics(_obs(t0, t_c=49.0), prev, st).suggested_class == "spike"
    assert run_l1_physics(_obs(t0, rh_pct=0.0), prev, st).suggested_class == "corrupt"
    assert run_l1_physics(_obs(t0, rh_pct=125.0), prev, st).suggested_class == "corrupt"

    frozen_hist = [
        _obs(t0 - timedelta(hours=h), t_c=30.0, p_hpa=985.0 + h * 0.2, rh_pct=50.0)
        for h in (3, 2, 1)
    ]
    short_flat_hist = [
        _obs(t0 - timedelta(hours=h), t_c=30.0, p_hpa=985.0 + h * 0.2, rh_pct=50.0) for h in (2, 1)
    ]
    short_run = run_l1_physics(
        _obs(t0, t_c=30.0, p_hpa=984.7, rh_pct=50.0),
        short_flat_hist,
        st,
    )
    assert short_run.suggested_class == "normal"

    res = run_l1_physics(_obs(t0, t_c=30.0, p_hpa=984.7, rh_pct=50.0), frozen_hist, st)
    assert res.suggested_class == "frozen"
    assert "t_c" in res.parameters


def test_l1_monsoon_rh_saturation_not_flagged_frozen_when_t_and_p_move() -> None:
    st = _station()
    t0 = datetime(2024, 6, 5, 9, 0, tzinfo=UTC)
    hist = [
        _obs(
            t0 - timedelta(hours=h),
            t_c=27.0 + h * 0.6,
            p_hpa=1004.0 + h * 0.5,
            rh_pct=99.5,
        )
        for h in (4, 3, 2, 1)
    ]
    verdict = evaluate_observation(
        _obs(t0, t_c=26.2, p_hpa=1003.4, rh_pct=99.5),
        hist,
        st,
    )
    assert verdict.verdict_class == "normal"
    assert verdict.is_anomaly is False
    assert "monsoon" in verdict.explanation.lower()


def test_l2_fits_12h_pressure_tide_and_flags_offset() -> None:
    t_start = datetime(2024, 1, 1, 0, 0, tzinfo=UTC)
    ts_list = [t_start + timedelta(hours=h) for h in range(24 * 14)]
    p_vals = [
        985.0
        + 1.6 * math.cos(2.0 * math.pi * ((t.hour + 77.2 / 15.0) - 10.0) / 12.0)
        + 0.7 * math.cos(2.0 * math.pi * ((t.hour + 77.2 / 15.0) - 9.0) / 24.0)
        for t in ts_list
    ]
    model = fit_harmonic_model(ts_list, p_vals, lon=77.2, min_scale=0.6)
    assert model is not None
    state = StationHarmonicState(p_model=model)

    check_ts = t_start + timedelta(days=15)
    normal_p = (
        985.0
        + 1.6 * math.cos(2.0 * math.pi * ((check_ts.hour + 77.2 / 15.0) - 10.0) / 12.0)
        + 0.7 * math.cos(2.0 * math.pi * ((check_ts.hour + 77.2 / 15.0) - 9.0) / 24.0)
    )
    assert run_l2_temporal(_obs(check_ts, p_hpa=normal_p), 77.2, state).suggested_class == "normal"
    bad = run_l2_temporal(_obs(check_ts, p_hpa=normal_p + 4.5), 77.2, state)
    assert bad.suggested_class in {"step_bias", "spike"}
    assert "p_hpa" in bad.parameters

    # Sustained moderate offset -> drift
    drift_res = run_l2_temporal(
        _obs(check_ts, p_hpa=normal_p + 1.5),
        77.2,
        state,
        recent_residuals={"p_hpa": [2.2] * 14},
    )
    assert drift_res.suggested_class == "drift"


def test_evaluate_observation_verdict_contract_and_cold_start() -> None:
    st = _station()
    t0 = datetime(2024, 5, 29, 9, 0, tzinfo=UTC)
    v = evaluate_observation(_obs(t0), [], st)
    payload = v.to_json_dict()
    assert payload["class"] == "normal"
    assert payload["simulated"] is True
    assert payload["confidence"] == 0.65
    assert set(payload["layer_scores"].keys()) == {"L0", "L1", "L2", "L3", "L4", "L5"}
    assert isinstance(payload["explanation"], str) and len(payload["explanation"]) > 10
