import math

import numpy as np
import pandas as pd
import pytest

from skyguard_ml.physics import (
    assert_consistent_pressure_type,
    c_to_f,
    dew_point_c,
    dew_point_c_array,
    expected_station_pressure_hpa,
    f_to_c,
    is_dew_point_sane,
    rh_from_dew_point,
)
from skyguard_ml.types import PressureType


def test_dew_point_and_rh_roundtrip() -> None:
    td = dew_point_c(30.0, 60.0)
    assert td is not None
    assert 21.0 < td < 22.0
    rh = rh_from_dew_point(30.0, td)
    assert rh is not None
    assert math.isclose(rh, 60.0, abs_tol=0.1)


@pytest.mark.parametrize("rh", [0.0, -5.0, -999.0, 100.5, float("nan"), float("inf")])
def test_dew_point_guards_invalid_rh(rh: float) -> None:
    assert dew_point_c(25.0, rh) is None


def test_dew_point_guards_extreme_temperature() -> None:
    assert dew_point_c(-243.04, 50.0) is None
    assert dew_point_c(float("nan"), 50.0) is None
    assert is_dew_point_sane(28.0, 100.0) is True
    assert is_dew_point_sane(28.0, -999.0) is False


def test_dew_point_vectorized_matches_scalar() -> None:
    t_arr = np.array([20.0, 35.0, 40.0, -999.0], dtype=np.float64)
    rh_arr = np.array([50.0, 0.0, 80.0, 50.0], dtype=np.float64)
    td_arr = dew_point_c_array(t_arr, rh_arr)
    assert math.isclose(float(td_arr[0]), dew_point_c(20.0, 50.0) or 0.0, abs_tol=1e-6)
    assert np.isnan(td_arr[1])
    assert math.isclose(float(td_arr[2]), dew_point_c(40.0, 80.0) or 0.0, abs_tol=1e-6)


def test_pressure_type_guard_rejects_mixing() -> None:
    mixed = pd.DataFrame({"pressure_type": ["station", "sea_level"]})
    with pytest.raises(ValueError, match="Never mix station pressure"):
        assert_consistent_pressure_type(mixed)

    station_only = pd.DataFrame({"pressure_type": ["station", "station"]})
    assert assert_consistent_pressure_type(station_only) == PressureType.STATION
    with pytest.raises(ValueError, match="Expected pressure_type=sea_level"):
        assert_consistent_pressure_type(station_only, expected=PressureType.SEA_LEVEL)


def test_elevation_pressure_and_temp_conversions() -> None:
    assert 995.0 < expected_station_pressure_hpa(100.0) < 1015.0
    assert expected_station_pressure_hpa(3256.0) < 700.0  # Leh
    assert math.isclose(f_to_c(c_to_f(37.0)), 37.0, abs_tol=1e-9)
