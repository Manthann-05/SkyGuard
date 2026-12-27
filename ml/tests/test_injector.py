import pandas as pd

from skyguard_ml.data.simulator import simulate_network
from skyguard_ml.data.stations import get_station_by_id
from skyguard_ml.inject.injector import InjectionConfig, inject_faults
from skyguard_ml.types import FaultClass


def test_injector_preserves_raw_baseline_and_injects_all_classes() -> None:
    stations = (get_station_by_id("IND-DEL-SAFD"), get_station_by_id("IND-MH-MUMB"))
    clean = simulate_network(
        start="2024-01-01T00:00:00Z",
        end="2024-04-30T23:00:00Z",
        stations=stations,
        seed=99,
        include_weather_events=False,
    )
    clean_snapshot = clean.copy(deep=True)
    cfg = InjectionConfig(seed=99, corrupt_per_station=4)
    result = inject_faults(clean, cfg)

    # Raw baseline must remain strictly untouched (immutable).
    pd.testing.assert_frame_equal(clean, clean_snapshot)
    pd.testing.assert_frame_equal(result.clean_df, clean_snapshot)

    injected_classes = {ev.fault_class for ev in result.events}
    expected = {
        FaultClass.SPIKE,
        FaultClass.FROZEN,
        FaultClass.DRIFT,
        FaultClass.STEP_BIAS,
        FaultClass.NOISE_BURST,
        FaultClass.COMM_GAP,
        FaultClass.CORRUPT,
    }
    assert expected.issubset(injected_classes)

    # Mandatory +3.0 °C Mungeshpur-style step bias case exists
    assert any(ev.subtype == "step_bias_3c" and ev.magnitude == 3.0 for ev in result.events)
    # Packet-level duplicate & out-of-order anomalies recorded separately
    pkt_subtypes = {p.subtype for p in result.packet_anomalies}
    assert {"duplicate", "out_of_order"}.issubset(pkt_subtypes)


def test_injector_is_deterministic_with_seed() -> None:
    clean = simulate_network(
        start="2024-01-01T00:00:00Z",
        end="2024-03-15T23:00:00Z",
        stations=(get_station_by_id("IND-RJ-JODH"),),
        seed=123,
        include_weather_events=False,
    )
    r1 = inject_faults(clean, InjectionConfig(seed=555))
    r2 = inject_faults(clean, InjectionConfig(seed=555))
    pd.testing.assert_frame_equal(r1.faulty_df, r2.faulty_df)
    assert [e.event_id for e in r1.events] == [e.event_id for e in r2.events]
