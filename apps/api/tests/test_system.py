from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient

from skyguard_api.db.base import Base
from skyguard_api.main import app
from skyguard_api.models import Station
from skyguard_api.routers.system import get_system_service
from skyguard_api.schemas.common import HealthzResponse, ModelInfoResponse, StationResponse
from skyguard_api.services.system import SystemService


class _FakeHealthRepo:
    async def ping(self) -> bool:
        return True


class _FakeStationRepo:
    async def list_stations(self, limit: int = 100) -> list[Station]:
        return []


def _override_service() -> SystemService:
    return SystemService(_FakeHealthRepo(), _FakeStationRepo())  # type: ignore[arg-type]


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app.dependency_overrides[get_system_service] = _override_service
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def test_healthz_returns_ok_and_request_id(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/healthz")
    assert resp.status_code == 200
    assert "X-Request-ID" in resp.headers
    payload = HealthzResponse.model_validate(resp.json())
    assert payload.status == "ok"
    assert payload.database == "connected"
    assert payload.service == "skyguard-api"


async def test_current_model_reports_phase4_status(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/models/current")
    assert resp.status_code == 200
    payload = ModelInfoResponse.model_validate(resp.json())
    assert payload.phase == "phase-4-intelligence"
    assert payload.status in {"l0_l5_active", "l0_l5_fallback"}
    assert payload.cascade_layers == ["L0", "L1", "L2", "L3", "L4", "L5"]
    assert payload.parity_scope == ["L0", "L1", "L3"]


async def test_stations_returns_empty_list(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/stations")
    assert resp.status_code == 200
    parsed = [StationResponse.model_validate(item) for item in resp.json()]
    assert parsed == []


async def test_metrics_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/metrics")
    assert resp.status_code == 200
    assert "skyguard_up 1" in resp.text


def test_metadata_contains_all_prd_tables() -> None:
    expected = {
        "stations",
        "observations",
        "ingest_events",
        "verdicts",
        "imputations",
        "alerts",
        "sensor_health",
        "feedback",
        "users",
        "api_keys",
        "audit_log",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))
    assert "simulated" in Base.metadata.tables["observations"].c
    assert "simulated" in Base.metadata.tables["verdicts"].c
    assert "pressure_type" in Base.metadata.tables["observations"].c
    assert "simulated" in Base.metadata.tables["stations"].c
    assert "simulated" in Base.metadata.tables["sensor_health"].c
    assert "severity_score" in Base.metadata.tables["verdicts"].c
    assert "severity_level" in Base.metadata.tables["verdicts"].c
    assert "explanation" in Base.metadata.tables["verdicts"].c
    _ = datetime.now(UTC)


def test_settings_normalize_postgres_url_and_require_prod_secrets() -> None:
    from skyguard_api.config import Settings

    s = Settings(database_url="postgres://u:p@db.internal:5432/skyguard", _env_file=None)  # type: ignore[call-arg]
    assert s.database_url == "postgresql+asyncpg://u:p@db.internal:5432/skyguard"

    s2 = Settings(database_url="postgresql://u:p@db.internal:5432/skyguard", _env_file=None)  # type: ignore[call-arg]
    assert s2.database_url == "postgresql+asyncpg://u:p@db.internal:5432/skyguard"

    neon = Settings(
        database_url="postgresql://u:p@ep-cool.neon.tech/neondb?sslmode=require&channel_binding=require",
        _env_file=None,  # type: ignore[call-arg]
    )
    assert neon.database_url == "postgresql+asyncpg://u:p@ep-cool.neon.tech/neondb?ssl=require"

    with pytest.raises(ValueError, match="ADMIN_API_KEY"):
        Settings(
            app_env="production",
            api_key_pepper="a" * 40,
            admin_api_key=None,
            _env_file=None,  # type: ignore[call-arg]
        )
