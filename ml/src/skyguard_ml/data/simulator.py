"""Seeded multi-station Indian AWS weather simulator (always tagged simulated=True).

Models:
- Regime-appropriate annual & 24h diurnal cycles for T, P, and RH.
- 12h tropical atmospheric pressure tide (critical PRD §4 domain rule).
- Monsoon saturation periods with RH near 100% while T and P continue moving.
- Coherent multi-station synoptic weather waves and simulated extreme-event analogs
  matching the dates/regimes of Biparjoy, Michaung, Remal, May 2024 heatwave, and monsoon onset.
"""

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from skyguard_ml.data.real_events import REAL_EVENT_WINDOWS
from skyguard_ml.data.stations import INDIA_STATIONS
from skyguard_ml.physics import expected_station_pressure_hpa
from skyguard_ml.types import ClimateRegime, FaultClass, PressureType, StationMeta

_REGIME_PARAMS: dict[ClimateRegime, tuple[float, float, float, float, float]] = {
    # (mean_t_c, annual_amp_t, diurnal_amp_t, base_rh, rh_annual_amp)
    ClimateRegime.COAST: (28.0, 3.2, 3.0, 77.0, 14.0),
    ClimateRegime.PLAINS: (25.5, 10.5, 6.2, 58.0, 22.0),
    ClimateRegime.DESERT: (27.5, 12.0, 8.2, 38.0, 19.0),
    ClimateRegime.HILLS: (15.5, 8.5, 5.0, 68.0, 18.0),
}


def _apply_weather_event_analogs(
    station: StationMeta,
    ts_index: pd.DatetimeIndex,
    t_c: NDArray[np.float64],
    p_hpa: NDArray[np.float64],
    rh_pct: NDArray[np.float64],
) -> tuple[NDArray[np.bool_], list[str]]:
    """Superimpose coherent simulated weather-event signatures over matching windows."""
    is_event = np.zeros(len(ts_index), dtype=bool)
    event_labels = [""] * len(ts_index)

    for ev in REAL_EVENT_WINDOWS:
        if station.id not in ev.affected_station_ids:
            continue
        mask = (ts_index >= ev.start_utc) & (ts_index <= ev.end_utc)
        if not np.any(mask):
            continue
        idx = np.flatnonzero(mask)
        n = len(idx)
        phase = np.linspace(0.0, np.pi, n)
        envelope = np.sin(phase) ** 1.3
        is_event[idx] = True
        for i in idx:
            event_labels[int(i)] = ev.id

        if ev.category == "cyclone":
            # Sharp cyclonic pressure dip, cooler air, saturated RH (genuine weather!)
            p_hpa[idx] -= 18.0 * envelope
            t_c[idx] -= 3.0 * envelope
            rh_pct[idx] = np.clip(rh_pct[idx] + 24.0 * envelope, 5.0, 100.0)
        elif ev.category == "heatwave":
            # Sustained regional heatwave anomaly shared across stations
            t_c[idx] += 7.5 * envelope
            rh_pct[idx] = np.clip(rh_pct[idx] - 14.0 * envelope, 8.0, 100.0)
            p_hpa[idx] -= 2.5 * envelope
        elif ev.category == "monsoon_onset":
            # Prolonged RH saturation near 98-100% while T & P keep diurnal motion
            rh_pct[idx] = np.clip(97.5 + 2.5 * np.sin(phase * 3.0), 94.0, 100.0)
            t_c[idx] -= 1.8 * envelope
            p_hpa[idx] -= 2.0 * envelope

    return is_event, event_labels


def simulate_network(
    *,
    start: str = "2023-01-01T00:00:00Z",
    end: str = "2024-12-31T23:00:00Z",
    cadence_s: int = 3600,
    stations: tuple[StationMeta, ...] = INDIA_STATIONS,
    seed: int = 2026073,
    include_weather_events: bool = True,
) -> pd.DataFrame:
    """Generate a reproducible simulated multi-station Indian AWS dataset."""
    if cadence_s <= 0:
        raise ValueError("cadence_s must be positive.")

    rng = np.random.default_rng(seed)
    ts_index = pd.date_range(start=start, end=end, freq=f"{cadence_s}s", tz="UTC")
    n = len(ts_index)

    # Fractional UTC hours and day-of-year for harmonic physics
    hours_utc = ts_index.hour.to_numpy(dtype=np.float64) + ts_index.minute.to_numpy(
        dtype=np.float64
    ) / 60.0
    doy = ts_index.day_of_year.to_numpy(dtype=np.float64)

    # Shared national synoptic wave (smooth AR(1)-like pressure & thermal drift)
    shared_p = np.zeros(n, dtype=np.float64)
    shared_t = np.zeros(n, dtype=np.float64)
    eps_p = rng.normal(0.0, 0.28, size=n)
    eps_t = rng.normal(0.0, 0.14, size=n)
    for i in range(1, n):
        shared_p[i] = 0.985 * shared_p[i - 1] + eps_p[i]
        shared_t[i] = 0.98 * shared_t[i - 1] + eps_t[i]

    frames: list[pd.DataFrame] = []
    for station in stations:
        mean_t, ann_t, diur_t, base_rh, rh_ann = _REGIME_PARAMS[station.regime]
        elev_adj = -0.002 * max(0.0, station.elevation_m - 200.0) if (
            station.regime != ClimateRegime.HILLS
        ) else 0.0
        # Approximate IST local solar hour (+5.5h)
        local_hour = hours_utc + station.lon / 15.0

        # Temperature: annual peak ~May-Jun (DOY ~150), diurnal peak ~14:30 local
        t_annual = ann_t * np.sin(2.0 * np.pi * (doy - 60.0) / 365.25)
        t_diurnal = diur_t * np.sin(2.0 * np.pi * (local_hour - 8.5) / 24.0)
        t_local_noise = rng.normal(0.0, 0.35, size=n)
        t_c = mean_t + elev_adj + t_annual + t_diurnal + shared_t + t_local_noise

        # Pressure: elevation baseline + annual monsoon low + 12h tropical tide (~1.6 hPa)
        base_p = expected_station_pressure_hpa(station.elevation_m)
        p_annual = -5.5 * np.sin(2.0 * np.pi * (doy - 70.0) / 365.25)
        p_tide_12h = 1.6 * np.cos(2.0 * np.pi * (local_hour - 10.0) / 12.0)
        p_diurnal_24h = 0.8 * np.cos(2.0 * np.pi * (local_hour - 9.0) / 24.0)
        p_local_noise = rng.normal(0.0, 0.22, size=n)
        p_hpa = base_p + p_annual + p_tide_12h + p_diurnal_24h + shared_p + p_local_noise

        # Humidity: peaks during SW monsoon (DOY ~210), anti-correlated with diurnal T
        rh_monsoon = rh_ann * np.sin(2.0 * np.pi * (doy - 120.0) / 365.25)
        rh_diurnal = -2.2 * t_diurnal
        rh_local_noise = rng.normal(0.0, 1.8, size=n)
        rh_pct = np.clip(base_rh + rh_monsoon + rh_diurnal + rh_local_noise, 5.0, 100.0)

        if include_weather_events:
            is_event, event_labels = _apply_weather_event_analogs(
                station, ts_index, t_c, p_hpa, rh_pct
            )
        else:
            is_event = np.zeros(n, dtype=bool)
            event_labels = [""] * n

        # Quantize to realistic station sensor resolution
        t_c = np.round(t_c / station.resolution_t_c) * station.resolution_t_c
        p_hpa = np.round(p_hpa / station.resolution_p_hpa) * station.resolution_p_hpa
        rh_pct = np.round(rh_pct / station.resolution_rh_pct) * station.resolution_rh_pct

        ground_truth = np.where(is_event, FaultClass.WEATHER_EVENT.value, FaultClass.NORMAL.value)

        frames.append(
            pd.DataFrame(
                {
                    "station_id": station.id,
                    "ts": ts_index,
                    "t_c": t_c,
                    "p_hpa": p_hpa,
                    "rh_pct": rh_pct,
                    "pressure_type": PressureType.STATION.value,
                    "source": "skyguard_simulator",
                    "simulated": True,
                    "ground_truth_class": ground_truth,
                    "weather_event_id": event_labels,
                }
            )
        )

    return pd.concat(frames, ignore_index=True)
