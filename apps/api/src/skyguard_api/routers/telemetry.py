"""Phase 3 REST and WebSocket endpoints for ingest, stations, verdicts, alerts, and live feed."""

import asyncio
import hmac
import logging
from datetime import datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Security,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.security import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncSession

from skyguard_api.config import get_settings
from skyguard_api.db.session import get_db_session
from skyguard_api.repositories.api_keys import ApiKeyRepository
from skyguard_api.repositories.telemetry import TelemetryRepository
from skyguard_api.schemas.common import StationResponse
from skyguard_api.schemas.telemetry import (
    AlertItem,
    IngestResponse,
    ObservationIngestRequest,
    SensorHealthItem,
    StationCreate,
    StationSeriesResponse,
    VerdictItem,
)
from skyguard_api.services.api_keys import ApiKeyService, IngestKeyIdentity, InvalidApiKeyError
from skyguard_api.services.telemetry import RedisStreamPublisher, TelemetryService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["telemetry"])
_station_api_key_header = APIKeyHeader(
    name="X-API-Key", scheme_name="StationIngestKey", auto_error=False
)
_admin_api_key_header = APIKeyHeader(
    name="X-Admin-Key", scheme_name="AdminApiKey", auto_error=False
)


def require_admin_key(
    secret: Annotated[str | None, Security(_admin_api_key_header)],
) -> None:
    expected = get_settings().admin_api_key
    if not expected:
        return
    if not secret or not hmac.compare_digest(secret, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid admin API key is required.",
            headers={"WWW-Authenticate": "ApiKey"},
        )


def get_telemetry_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TelemetryService:
    settings = get_settings()
    return TelemetryService(
        TelemetryRepository(session),
        publisher=RedisStreamPublisher(settings.redis_url),
    )


TelemetryServiceDep = Annotated[TelemetryService, Depends(get_telemetry_service)]


async def get_ingest_api_key(
    secret: Annotated[str | None, Security(_station_api_key_header)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IngestKeyIdentity:
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A station ingest API key is required.",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    service = ApiKeyService(
        ApiKeyRepository(session),
        TelemetryRepository(session),
        get_settings().api_key_pepper,
    )
    try:
        return await service.authenticate_ingest_key(secret)
    except InvalidApiKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The station ingest API key is invalid or inactive.",
            headers={"WWW-Authenticate": "ApiKey"},
        ) from exc


@router.post("/stations", response_model=StationResponse, status_code=status.HTTP_201_CREATED)
async def upsert_station(
    payload: StationCreate,
    service: TelemetryServiceDep,
    _: Annotated[None, Depends(require_admin_key)],
) -> StationResponse:
    return await service.register_station(payload)


@router.get("/stations/{station_id}", response_model=StationResponse)
async def get_station(
    station_id: str,
    service: TelemetryServiceDep,
) -> StationResponse:
    station = await service.get_station(station_id)
    if station is None:
        raise HTTPException(status_code=404, detail=f"Station '{station_id}' not found.")
    return station


@router.get("/stations/{station_id}/series", response_model=StationSeriesResponse)
async def get_station_series(
    station_id: str,
    service: TelemetryServiceDep,
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    limit: int = Query(default=240, ge=1, le=5000),
) -> StationSeriesResponse:
    station = await service.get_station(station_id)
    if station is None:
        raise HTTPException(status_code=404, detail=f"Station '{station_id}' not found.")
    return await service.get_series(station_id, start=start, end=end, limit=limit)


@router.post(
    "/observations",
    response_model=IngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_observations(
    payload: ObservationIngestRequest,
    service: TelemetryServiceDep,
    api_key: Annotated[IngestKeyIdentity, Depends(get_ingest_api_key)],
) -> IngestResponse:
    if any(item.station_id != api_key.station_id for item in payload.observations):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The station API key cannot ingest observations for another station.",
        )
    try:
        return await service.ingest_observations(payload.observations)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/alerts", response_model=list[AlertItem])
async def list_alerts(
    service: TelemetryServiceDep,
    alert_status: str | None = Query(default=None, alias="status"),
    station_id: str | None = Query(default=None),
    severity_level: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[AlertItem]:
    return await service.list_alerts(
        status=alert_status,
        station_id=station_id,
        severity_level=severity_level,
        limit=limit,
    )


@router.get("/verdicts", response_model=list[VerdictItem])
async def list_verdicts(
    service: TelemetryServiceDep,
    station_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[VerdictItem]:
    return await service.list_verdicts(station_id=station_id, limit=limit)


@router.get("/health/sensors", response_model=list[SensorHealthItem])
async def list_sensor_health(
    service: TelemetryServiceDep,
    station_id: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[SensorHealthItem]:
    return await service.list_sensor_health(station_id=station_id, limit=limit)


@router.websocket("/live")
async def live_verdicts(websocket: WebSocket) -> None:
    """Stream finalized verdicts from Redis Pub/Sub to connected clients."""
    from redis.asyncio import Redis

    await websocket.accept()
    settings = get_settings()
    client = Redis.from_url(settings.redis_url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(settings.redis_channel_verdicts)
    try:
        while True:
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message.get("data"):
                await websocket.send_text(str(message["data"]))
            else:
                # Keep coroutine cooperative and detect disconnects cleanly
                await asyncio.sleep(0.05)
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected from /api/v1/live")
    except Exception as exc:
        logger.warning("WebSocket /api/v1/live error: %s", exc)
    finally:
        await pubsub.unsubscribe(settings.redis_channel_verdicts)
        await pubsub.aclose()
        await client.aclose()
