from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from skyguard_api.db.session import get_db_session
from skyguard_api.repositories.system import HealthRepository, StationRepository
from skyguard_api.schemas.common import (
    HealthzResponse,
    ModelInfoResponse,
    StationResponse,
)
from skyguard_api.services.system import SystemService

router = APIRouter(prefix="/api/v1", tags=["system"])


def get_system_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SystemService:
    return SystemService(HealthRepository(session), StationRepository(session))


ServiceDep = Annotated[SystemService, Depends(get_system_service)]


@router.get("/healthz", response_model=HealthzResponse)
async def healthz(service: ServiceDep) -> HealthzResponse:
    return await service.get_health()


@router.get("/metrics", response_class=PlainTextResponse)
async def metrics() -> str:
    return (
        "# HELP skyguard_up API process liveness indicator.\n"
        "# TYPE skyguard_up gauge\n"
        "skyguard_up 1\n"
    )


@router.get("/stations", response_model=list[StationResponse])
async def list_stations(
    service: ServiceDep,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[StationResponse]:
    return await service.list_stations(limit=limit)


@router.get("/models/current", response_model=ModelInfoResponse)
async def current_model(
    service: ServiceDep,
) -> ModelInfoResponse:
    return service.get_current_model()
