from datetime import UTC, datetime

from skyguard_api.config import get_settings
from skyguard_api.repositories.system import HealthRepository, StationRepository
from skyguard_api.schemas.common import HealthzResponse, ModelInfoResponse, StationResponse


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
        return ModelInfoResponse(
            model_version=settings.model_version,
            phase="phase-3-core-detection",
            status="l0_l1_l2_active",
            cascade_layers=["L0", "L1", "L2", "L3", "L4", "L5"],
            parity_scope=["L0", "L1", "L3"],
            metrics={},
        )
