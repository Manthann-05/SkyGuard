"""Shared Pydantic schemas (single source of truth for OpenAPI)."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class VerdictClass(StrEnum):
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


class SeverityLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class PressureType(StrEnum):
    STATION = "station"
    SEA_LEVEL = "sea_level"


class HealthzResponse(BaseModel):
    status: str = Field(examples=["ok"])
    service: str = Field(examples=["skyguard-api"])
    model_version: str
    database: str = Field(examples=["connected"])
    ts: datetime


class StationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    lat: float
    lon: float
    elevation_m: float
    cadence_s: int
    pressure_type: PressureType
    region: str | None = None
    simulated: bool = False


class EvidenceItem(BaseModel):
    layer: str
    code: str
    value: float | str | None = None


class CorrectedValue(BaseModel):
    t_c: float | None = None
    p_hpa: float | None = None
    rh_pct: float | None = None
    interval: list[float] | None = None
    method: str | None = None


class VerdictResponse(BaseModel):
    station_id: str
    ts: datetime
    verdict_class: VerdictClass = Field(alias="class")
    confidence: float = Field(ge=0.0, le=1.0)
    severity_score: float = Field(ge=0.0)
    severity_level: SeverityLevel
    parameters: list[str]
    evidence: list[EvidenceItem]
    explanation: str
    corrected: CorrectedValue | None = None
    model_version: str
    simulated: bool

    model_config = ConfigDict(populate_by_name=True)


class ModelInfoResponse(BaseModel):
    model_version: str
    phase: str
    status: str
    cascade_layers: list[str]
    parity_scope: list[str]
    metrics: dict[str, Any]
