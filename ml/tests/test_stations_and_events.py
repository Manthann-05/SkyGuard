import pytest

from skyguard_ml.data.real_events import REAL_EVENT_WINDOWS
from skyguard_ml.data.stations import INDIA_STATIONS, get_station_by_id, get_stations
from skyguard_ml.types import ClimateRegime, DataSplit


def test_station_manifest_counts_and_coverage() -> None:
    assert 25 <= len(INDIA_STATIONS) <= 40
    ids = [s.id for s in INDIA_STATIONS]
    assert len(ids) == len(set(ids)), "Duplicate station IDs found"

    held_out = get_stations(split=DataSplit.HELD_OUT)
    assert len(held_out) >= 4
    held_out_regimes = {s.regime for s in held_out}
    assert held_out_regimes == set(ClimateRegime)

    for regime in ClimateRegime:
        assert len(get_stations(regime=regime)) >= 5


def test_real_events_reference_valid_stations() -> None:
    event_ids = {ev.id for ev in REAL_EVENT_WINDOWS}
    assert {
        "cyclone-biparjoy-2023",
        "cyclone-michaung-2023",
        "cyclone-remal-2024",
        "heatwave-north-2024",
        "monsoon-onset-2024",
    }.issubset(event_ids)
    for ev in REAL_EVENT_WINDOWS:
        assert ev.start_utc < ev.end_utc
        for sid in ev.affected_station_ids:
            assert get_station_by_id(sid).id == sid


def test_unknown_station_raises() -> None:
    with pytest.raises(KeyError):
        get_station_by_id("IND-UNKNOWN-99")
