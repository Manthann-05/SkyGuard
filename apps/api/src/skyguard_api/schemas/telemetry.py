"""Pydantic v2 contracts for ingest, stations, series, verdicts, and alerts."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from skyguard_api.schemas.common import PressureType, SeverityLevel, VerdictClass


class StationCreate(BaseModel):
    id: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    elevation_m: float = Field(ge=-500.0, le=9000.0)
    cadence_s: int = Field(default=3600, ge=1, le=86400)
    pressure_type: PressureType = PressureType.STATION
    region: str | None = Field(default=None, max_length=64)
    simulated: bool = False


class ObservationIn(BaseModel):
    station_id: str = Field(min_length=2, max_length=64)
    ts: datetime
    t_c: float | None = None
    p_hpa: float | None = None
    rh_pct: float | None = None
    pressure_type: PressureType = PressureType.STATION
    source: str = Field(default="api", min_length=1, max_length=64)
    simulated: bool = False

    @field_validator("ts")
    @classmethod
    def ensure_tz_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp 'ts' must include timezone offset (UTC recommended).")
        return value


class ObservationIngestRequest(BaseModel):
    observations: list[ObservationIn] = Field(min_length=1, max_length=1000)


class IngestResponse(BaseModel):
    accepted_count: int
    quarantined_count: int
    queued_count: int
    station_ids: list[str]
    request_received_at: datetime


class VerdictItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: UUID
    station_id: str
    ts: datetime
    verdict_class: VerdictClass = Field(alias="class")
    confidence: float = Field(ge=0.0, le=1.0)
    severity_score: float = Field(ge=0.0)
    severity_level: SeverityLevel
    parameters: list[str]
    layer_scores: dict[str, Any]
    evidence: list[dict[str, Any]]
    explanation: str
    model_version: str
    simulated: bool
    created_at: datetime


class AlertItem(BaseModel):
    id: UUID
    verdict_id: UUID
    status: str
    opened_at: datetime
    closed_at: datetime | None = None
    verdict: VerdictItem


class SeriesPoint(BaseModel):
    ts: datetime
    t_c: float | None = None
    p_hpa: float | None = None
    rh_pct: float | None = None
    pressure_type: PressureType
    source: str
    simulated: bool
    verdict_class: VerdictClass | None = None
    confidence: float | None = None
    severity_level: SeverityLevel | None = None
    explanation: str | None = None
    imputed_t_c: float | None = None
    imputed_p_hpa: float | None = None
    imputed_rh_pct: float | None = None


class StationSeriesResponse(BaseModel):
    station_id: str
    count: int
    points: list[SeriesPoint]


class SensorHealthItem(BaseModel):
    station_id: str
    parameter: str
    day: str
    score: float = Field(ge=0.0, le=100.0)
    drift_rate: float | None = None
    days_to_oot_low: int | None = None
    days_to_oot_high: int | None = None
    simulated: bool = False


class DemoSeedResponse(BaseModel):
    dataset: str
    simulated: bool
    station_count: int
    generated_observation_count: int
    accepted_observation_count: int
    queued_observation_count: int
    window_start: datetime
    window_end: datetime
