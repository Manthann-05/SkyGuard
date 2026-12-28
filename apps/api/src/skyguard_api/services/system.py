import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skyguard_api.config import get_settings
from skyguard_api.repositories.system import HealthRepository, StationRepository
from skyguard_api.schemas.common import HealthzResponse, ModelInfoResponse, StationResponse


def _load_measured_metrics(report_path: str) -> dict[str, Any]:
    path = Path(report_path)
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        full_model = raw.get("models", {}).get("skyguard_full_l0_l5", {})
        return {
            "data_mode": raw.get("data_mode", "simulated"),
            "simulated": raw.get("simulated", True),
            "test_temporal_2024": full_model.get("test_temporal_2024", {}).get("event_metrics", {}),
            "test_spatial_held_out_2024": full_model.get("test_spatial_held_out_2024", {}).get(
                "event_metrics", {}
            ),
            "drift_cusum_check": raw.get("drift_cusum_check", {}),
        }
    except Exception:
        return {}


class SystemService:
    def __init__(
        self,
        health_repo: HealthRepository,
        station_repo: StationRepository,
    ) -> None:
        self._health_repo = health_repo
        self._station_repo = station_repo

    async def get_health(self) -> HealthzResponse:
        settings = get_settings()
        try:
            db_ok = await self._health_repo.ping()
            db_status = "connected" if db_ok else "unreachable"
        except Exception:
            db_status = "unavailable"
        return HealthzResponse(
            status="ok" if db_status == "connected" else "degraded",
            service="skyguard-api",
            model_version=settings.model_version,
            database=db_status,
            ts=datetime.now(UTC),
        )

    async def list_stations(self, limit: int = 100) -> list[StationResponse]:
        rows = await self._station_repo.list_stations(limit=limit)
        return [StationResponse.model_validate(row) for row in rows]

    def get_current_model(self) -> ModelInfoResponse:
        settings = get_settings()
        measured = _load_measured_metrics(settings.eval_report_path)
        return ModelInfoResponse(
            model_version=settings.model_version,
            phase="phase-4-intelligence",
            status="l0_l5_active" if measured else "l0_l5_fallback",
            cascade_layers=["L0", "L1", "L2", "L3", "L4", "L5"],
            parity_scope=["L0", "L1", "L3"],
            metrics=measured,
        )
