"""Shared typed domain definitions for SkyGuard data, faults, and evaluation."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class PressureType(StrEnum):
    STATION = "station"
    SEA_LEVEL = "sea_level"


class ClimateRegime(StrEnum):
    COAST = "coast"
    PLAINS = "plains"
    DESERT = "desert"
    HILLS = "hills"


class DataSplit(StrEnum):
    TRAIN = "train"
    HELD_OUT = "held_out"


class ParameterName(StrEnum):
    T_C = "t_c"
    P_HPA = "p_hpa"
    RH_PCT = "rh_pct"


class FaultClass(StrEnum):
    NORMAL = "normal"
    WEATHER_EVENT = "weather_event"
    SPIKE = "spike"
    FROZEN = "frozen"
    DRIFT = "drift"
    STEP_BIAS = "step_bias"
    NOISE_BURST = "noise_burst"
    COMM_GAP = "comm_gap"
    CORRUPT = "corrupt"
    UNCERTAIN = "uncertain"


# Fault classes considered actionable sensor/data anomalies in binary F1 evaluation.
ANOMALY_CLASSES: frozenset[FaultClass] = frozenset(
    {
        FaultClass.SPIKE,
        FaultClass.FROZEN,
        FaultClass.DRIFT,
        FaultClass.STEP_BIAS,
        FaultClass.NOISE_BURST,
        FaultClass.COMM_GAP,
        FaultClass.CORRUPT,
    }
)


@dataclass(frozen=True, slots=True)
class StationMeta:
    id: str
    name: str
    state: str
    lat: float
    lon: float
    elevation_m: float
    regime: ClimateRegime
    split: DataSplit
    cadence_s: int = 3600
    default_pressure_type: PressureType = PressureType.STATION
    noaa_isd_id: str | None = None
    resolution_t_c: float = 0.1
    resolution_p_hpa: float = 0.1
    resolution_rh_pct: float = 0.5


@dataclass(frozen=True, slots=True)
class RealEventWindow:
    id: str
    name: str
    category: str  # cyclone | heatwave | monsoon_onset
    start_utc: datetime
    end_utc: datetime
    affected_regimes: tuple[ClimateRegime, ...]
    affected_station_ids: tuple[str, ...]
    notes: str


@dataclass(frozen=True, slots=True)
class FaultEvent:
    event_id: str
    station_id: str
    fault_class: FaultClass
    subtype: str
    parameter: str  # t_c | p_hpa | rh_pct | packet
    start_idx: int
    end_idx: int  # inclusive
    start_ts: datetime
    end_ts: datetime
    magnitude: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PacketAnomaly:
    station_id: str
    ts: datetime
    subtype: str  # duplicate | out_of_order | sentinel | unit_mixup
    fault_class: FaultClass
    raw_payload: dict[str, Any]
