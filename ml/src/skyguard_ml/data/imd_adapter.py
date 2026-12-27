"""Pluggable adapter interface for live or mentor-provided IMD AWS feeds (PRD §2)."""

import csv
import io
from typing import Protocol

import pandas as pd

from skyguard_ml.types import PressureType


class AwsFeedAdapter(Protocol):
    """Protocol that any external AWS data provider (IMD, state network, MQTT) implements."""

    def parse(self, raw_payload: str, station_id: str) -> pd.DataFrame: ...


class CsvAwsAdapter:
    """Generic CSV adapter mapping configurable column names into SkyGuard canonical schema."""

    def __init__(
        self,
        *,
        ts_col: str = "ts",
        t_col: str = "t_c",
        p_col: str = "p_hpa",
        rh_col: str = "rh_pct",
        pressure_type: PressureType = PressureType.STATION,
        source: str = "imd_aws",
    ) -> None:
        self._ts_col = ts_col
        self._t_col = t_col
        self._p_col = p_col
        self._rh_col = rh_col
        self._pressure_type = pressure_type
        self._source = source

    def parse(self, raw_payload: str, station_id: str) -> pd.DataFrame:
        reader = csv.DictReader(io.StringIO(raw_payload))
        rows = list(reader)
        if not rows:
            return pd.DataFrame(
                columns=[
                    "station_id",
                    "ts",
                    "t_c",
                    "p_hpa",
                    "rh_pct",
                    "pressure_type",
                    "source",
                    "simulated",
                ]
            )
        required = {self._ts_col, self._t_col, self._p_col, self._rh_col}
        fieldnames = set(reader.fieldnames or [])
        missing = required - fieldnames
        if missing:
            raise ValueError(f"IMD CSV feed missing required columns: {sorted(missing)}")

        raw_df = pd.DataFrame(rows)
        out = pd.DataFrame(
            {
                "station_id": station_id,
                "ts": pd.to_datetime(raw_df[self._ts_col], utc=True, errors="coerce"),
                "t_c": pd.to_numeric(raw_df[self._t_col], errors="coerce"),
                "p_hpa": pd.to_numeric(raw_df[self._p_col], errors="coerce"),
                "rh_pct": pd.to_numeric(raw_df[self._rh_col], errors="coerce"),
                "pressure_type": self._pressure_type.value,
                "source": self._source,
                "simulated": False,
            }
        )
        return out.dropna(subset=["ts"]).sort_values("ts").reset_index(drop=True)
