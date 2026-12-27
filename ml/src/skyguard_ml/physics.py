"""Meteorological physics helpers with strict domain guards."""

import math

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from skyguard_ml.types import PressureType

# Magnus-Tetens constants (Alduchov & Eskridge 1996, matching PRD §4).
_MAGNUS_A = 17.625
_MAGNUS_B = 243.04

# Broad physical bounds for Indian AWS observations (used for sanity checks).
MIN_TEMP_C = -50.0
MAX_TEMP_C = 60.0
MIN_STATION_PRESSURE_HPA = 500.0  # high-altitude Himalayan stations (~5 km)
MAX_SEA_LEVEL_PRESSURE_HPA = 1060.0
MIN_SEA_LEVEL_PRESSURE_HPA = 870.0  # extreme cyclonic core minimum
MAX_PRESSURE_HPA = 1085.0
MIN_RH_PCT = 0.0
MAX_RH_PCT = 100.0


def dew_point_c(t_c: float, rh_pct: float) -> float | None:
    """Compute dew point (°C) via Magnus-Tetens with strict domain guards.

    Returns None for non-finite inputs, RH outside (0, 100], or degenerate denominators.
    """
    if not (math.isfinite(t_c) and math.isfinite(rh_pct)):
        return None
    if rh_pct <= 0.0 or rh_pct > 100.0:
        return None
    denom_t = _MAGNUS_B + t_c
    if abs(denom_t) < 1e-6 or denom_t <= 0.0:
        return None
    gamma = math.log(rh_pct / 100.0) + (_MAGNUS_A * t_c) / denom_t
    denom_g = _MAGNUS_A - gamma
    if abs(denom_g) < 1e-6:
        return None
    return (_MAGNUS_B * gamma) / denom_g


def dew_point_c_array(
    t_c: NDArray[np.float64],
    rh_pct: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Vectorized Magnus-Tetens dew point returning NaN outside valid domains."""
    out = np.full_like(t_c, np.nan, dtype=np.float64)
    valid = (
        np.isfinite(t_c)
        & np.isfinite(rh_pct)
        & (rh_pct > 0.0)
        & (rh_pct <= 100.0)
        & (t_c > -_MAGNUS_B + 1e-3)
    )
    if not np.any(valid):
        return out
    tv = t_c[valid]
    rhv = rh_pct[valid]
    gamma = np.log(rhv / 100.0) + (_MAGNUS_A * tv) / (_MAGNUS_B + tv)
    denom = _MAGNUS_A - gamma
    safe = np.abs(denom) > 1e-6
    td = np.full_like(tv, np.nan, dtype=np.float64)
    td[safe] = (_MAGNUS_B * gamma[safe]) / denom[safe]
    out[valid] = td
    return out


def rh_from_dew_point(t_c: float, td_c: float) -> float | None:
    """Compute relative humidity (%) from air temperature and dew point (°C)."""
    if not (math.isfinite(t_c) and math.isfinite(td_c)):
        return None
    denom_t = _MAGNUS_B + t_c
    denom_td = _MAGNUS_B + td_c
    if denom_t <= 0.0 or denom_td <= 0.0:
        return None
    exponent = (_MAGNUS_A * td_c) / denom_td - (_MAGNUS_A * t_c) / denom_t
    # Clamp exponent to avoid overflow on corrupt td_c >> t_c inputs.
    if exponent > 20.0:
        return 100.0
    if exponent < -50.0:
        return 0.0
    rh = 100.0 * math.exp(exponent)
    return max(0.0, min(100.0, rh))


def expected_station_pressure_hpa(elevation_m: float, sea_level_hpa: float = 1013.25) -> float:
    """Approximate standard-atmosphere station pressure from elevation (ISA formula)."""
    clamped_elev = max(-500.0, min(9000.0, elevation_m))
    return float(sea_level_hpa * ((1.0 - 2.25577e-5 * clamped_elev) ** 5.25588))


def assert_consistent_pressure_type(
    df: pd.DataFrame,
    expected: PressureType | None = None,
) -> PressureType:
    """Ensure a DataFrame never mixes station pressure and sea-level pressure."""
    if "pressure_type" not in df.columns:
        raise ValueError("Missing required 'pressure_type' column.")
    unique_types = {str(v) for v in df["pressure_type"].dropna().unique()}
    if not unique_types:
        raise ValueError("Column 'pressure_type' contains no non-null values.")
    if len(unique_types) > 1:
        raise ValueError(
            f"Mixed pressure types detected ({sorted(unique_types)}). "
            "Never mix station pressure with sea-level pressure."
        )
    only_type = PressureType(next(iter(unique_types)))
    if expected is not None and only_type != expected:
        raise ValueError(f"Expected pressure_type={expected.value}, got {only_type.value}.")
    return only_type


def is_dew_point_sane(t_c: float, rh_pct: float, tolerance_c: float = 0.5) -> bool:
    """Verify dew point does not exceed air temperature (beyond rounding tolerance)."""
    td = dew_point_c(t_c, rh_pct)
    if td is None:
        return False
    return td <= t_c + tolerance_c


def c_to_f(t_c: float) -> float:
    return t_c * 9.0 / 5.0 + 32.0


def f_to_c(t_f: float) -> float:
    return (t_f - 32.0) * 5.0 / 9.0
