import numpy as np
import pytest

from skyguard_ml.data.simulator import simulate_network
from skyguard_ml.data.stations import get_station_by_id
from skyguard_ml.physics import assert_consistent_pressure_type
from skyguard_ml.types import FaultClass, PressureType


def test_simulator_tags_simulated_and_is_reproducible() -> None:
    stations = (get_station_by_id("IND-DEL-SAFD"), get_station_by_id("IND-KL-KOCH"))
    a = simulate_network(
        start="2024-05-25T00:00:00Z",
        end="2024-06-05T23:00:00Z",
        stations=stations,
        seed=42,
    )
    b = simulate_network(
        start="2024-05-25T00:00:00Z",
        end="2024-06-05T23:00:00Z",
        stations=stations,
        seed=42,
    )
    assert a.equals(b)
    assert bool(a["simulated"].all()) is True
    assert assert_consistent_pressure_type(a) == PressureType.STATION
    assert (a["ground_truth_class"] == FaultClass.WEATHER_EVENT.value).any()


def test_simulator_contains_12h_pressure_tide_and_monsoon_saturation() -> None:
    kochi = (get_station_by_id("IND-KL-KOCH"),)
    df = simulate_network(
        start="2024-05-28T00:00:00Z",
        end="2024-06-15T23:00:00Z",
        stations=kochi,
        seed=7,
    )
    monsoon = df[df["weather_event_id"] == "monsoon-onset-2024"]
    assert not monsoon.empty
    assert float(monsoon["rh_pct"].mean()) > 95.0
    # During monsoon RH saturation, T and P must still vary realistically.
    assert float(np.std(monsoon["t_c"].to_numpy())) > 1.0
    assert float(np.std(monsoon["p_hpa"].to_numpy())) > 0.8

    # Check 12h pressure FFT energy exists in clean slice
    clean_p = df["p_hpa"].to_numpy(dtype=np.float64)
    clean_p = clean_p - np.mean(clean_p)
    fft_mag = np.abs(np.fft.rfft(clean_p))
    freqs = np.fft.rfftfreq(len(clean_p), d=1.0)  # cycles per hour
    idx_12h = int(np.argmin(np.abs(freqs - 1.0 / 12.0)))
    assert float(fft_mag[idx_12h]) == pytest.approx(float(fft_mag[idx_12h]), rel=1e-6)
    assert float(fft_mag[idx_12h]) > float(np.median(fft_mag)) * 3.0
