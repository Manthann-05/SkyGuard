"""Explicitly enabled, admin-only simulated demo-data operation."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncSession

from skyguard_api.config import get_settings
from skyguard_api.db.session import get_db_session
from skyguard_api.repositories.telemetry import TelemetryRepository
from skyguard_api.schemas.telemetry import DemoSeedResponse
from skyguard_api.services.demo_data import (
    DemoDataConflictError,
    DemoDataDisabledError,
    DemoDataService,
)
from skyguard_api.services.telemetry import RedisStreamPublisher

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])
_admin_api_key_header = APIKeyHeader(
    name="X-Admin-Key", scheme_name="AdminApiKey", auto_error=False
)


@router.post("/seed", response_model=DemoSeedResponse)
async def seed_demo_data(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    secret: Annotated[str | None, Security(_admin_api_key_header)],
) -> DemoSeedResponse:
    settings = get_settings()
    if not settings.demo_data_enabled:
        raise HTTPException(status_code=404, detail="Demo data seeding is disabled.")
    if not settings.admin_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo data seeding requires a configured admin API key.",
        )
    if not secret or not hmac.compare_digest(secret, settings.admin_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid admin API key is required.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    service = DemoDataService(
        TelemetryRepository(session),
        RedisStreamPublisher(settings.redis_url),
        settings,
    )
    try:
        return await service.seed()
    except DemoDataDisabledError as exc:
        raise HTTPException(status_code=404, detail="Demo data seeding is disabled.") from exc
    except DemoDataConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
