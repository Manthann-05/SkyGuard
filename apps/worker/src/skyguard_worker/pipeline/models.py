"""Shared typed pipeline data structures for L0–L2 (and extensible to L3–L5)."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class StationContext:
    station_id: str
    lat: float
    lon: float
    elevation_m: float
    cadence_s: int = 3600
    pressure_type: str = "station"
    resolution_t_c: float = 0.1
    resolution_p_hpa: float = 0.1
    resolution_rh_pct: float = 0.5


@dataclass(frozen=True, slots=True)
class ObservationInput:
    station_id: str
    ts: datetime
    t_c: float | None
    p_hpa: float | None
    rh_pct: float | None
    pressure_type: str = "station"
    source: str = "api"
    simulated: bool = False
    is_duplicate: bool = False
    is_out_of_order: bool = False


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    layer: str
    code: str
    value: float | str | None = None
    parameter: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"layer": self.layer, "code": self.code}
        if self.value is not None:
            payload["value"] = self.value
        if self.parameter is not None:
            payload["parameter"] = self.parameter
        return payload


@dataclass(frozen=True, slots=True)
class LayerResult:
    layer: str
    score: float  # 0.0 (clean) .. 1.0 (strong anomaly)
    suggested_class: str  # normal | spike | frozen | comm_gap | corrupt | drift | step_bias
    parameters: tuple[str, ...] = ()
    evidence: tuple[EvidenceRecord, ...] = ()
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class VerdictPayload:
    station_id: str
    ts: datetime
    verdict_class: str
    confidence: float
    severity_score: float
    severity_level: str
    parameters: list[str]
    layer_scores: dict[str, float]
    evidence: list[dict[str, Any]]
    explanation: str
    model_version: str
    simulated: bool
    is_anomaly: bool

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "station_id": self.station_id,
            "ts": self.ts.isoformat(),
            "class": self.verdict_class,
            "confidence": round(self.confidence, 4),
            "severity_score": round(self.severity_score, 4),
            "severity_level": self.severity_level,
            "parameters": self.parameters,
            "layer_scores": {k: round(v, 4) for k, v in self.layer_scores.items()},
            "evidence": self.evidence,
            "explanation": self.explanation,
            "model_version": self.model_version,
            "simulated": self.simulated,
            "is_anomaly": self.is_anomaly,
        }
