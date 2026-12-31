from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from skyguard_api.config import Settings
from skyguard_api.db.session import get_db_session
from skyguard_api.main import app
from skyguard_api.repositories.telemetry import TelemetryRepository
from skyguard_api.routers import demo as demo_router
from skyguard_api.schemas.common import StationResponse
from skyguard_api.schemas.telemetry import DemoSeedResponse, ObservationIn, StationCreate
from skyguard_api.services.demo_data import (
    DEMO_DATASET,
    DEMO_STATIONS,
    DemoDataService,
    build_demo_observations,
)


class _MemoryTelemetryRepository:
    def __init__(self) -> None:
        self.stations: dict[str, StationResponse] = {}
        self.observations: dict[tuple[str, datetime], ObservationIn] = {}

    async def get_station(self, station_id: str) -> StationResponse | None:
        return self.stations.get(station_id)

    async def upsert_station(self, payload: StationCreate) -> StationResponse:
        station = StationResponse.model_validate(payload.model_dump())
        self.stations[station.id] = station
        return station

    async def get_observation_ingest_state(
        self,
        items: list[ObservationIn],
    ) -> tuple[dict[str, datetime], set[tuple[str, datetime]]]:
        latest: dict[str, datetime] = {}
        for station_id, ts in self.observations:
            latest[station_id] = max(ts, latest.get(station_id, ts))
        keys = {
            (item.station_id, item.ts)
            for item in items
            if (item.station_id, item.ts) in self.observations
        }
        return latest, keys

    async def insert_observations_immutable(
        self,
        items: list[ObservationIn],
    ) -> tuple[list[ObservationIn], list[ObservationIn]]:
        accepted: list[ObservationIn] = []
        duplicates: list[ObservationIn] = []
        for item in items:
            key = (item.station_id, item.ts)
            if key in self.observations:
                duplicates.append(item)
            else:
                self.observations[key] = item
                accepted.append(item)
        return accepted, duplicates

    async def record_ingest_event(self, **_kwargs: object) -> None:
        raise AssertionError("The deterministic seed must not quarantine observations.")

    async def commit(self) -> None:
        return None


class _MemoryPublisher:
    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    async def publish(self, _stream: str, fields: dict[str, str]) -> str:
        self.messages.append(fields)
        return str(len(self.messages))


def test_demo_observations_are_complete_simulated_and_deterministic() -> None:
    now = datetime(2026, 12, 31, 14, 43, tzinfo=UTC)
    observations, start, end = build_demo_observations(now)
    repeated, repeated_start, repeated_end = build_demo_observations(now + timedelta(minutes=10))

    assert len(DEMO_STATIONS) == 8
    assert observations == repeated
    assert start == repeated_start
    assert end == repeated_end
    assert end - start == timedelta(hours=71)
    assert len(observations) == 8 * 72
    assert all(
        item.simulated
        and item.source == "skyguard_demo"
        and item.t_c is not None
        and item.p_hpa is not None
        and item.rh_pct is not None
        for item in observations
    )
    assert {item.station_id for item in observations} == {
        station.station.id for station in DEMO_STATIONS
    }
    drift_temps = [
        float(item.t_c)
        for item in observations
        if item.station_id == "SIM-MUMBAI-DRIFT" and item.t_c is not None
    ]
    assert len(drift_temps) == 72
    assert drift_temps[-1] - drift_temps[0] >= 2.0


@pytest.mark.asyncio
async def test_demo_seed_is_idempotent_and_only_queues_new_observations() -> None:
    repository = _MemoryTelemetryRepository()
    publisher = _MemoryPublisher()
    service = DemoDataService(
        cast(TelemetryRepository, repository),
        publisher,
        Settings(demo_data_enabled=True, _env_file=None),
    )
    now = datetime(2026, 12, 31, 14, tzinfo=UTC)

    first = await service.seed(now)
    first_queue_size = len(publisher.messages)
    repeated = await service.seed(now)
    later = await service.seed(now + timedelta(hours=1))

    assert first.dataset == DEMO_DATASET
    assert first.simulated is True
    assert first.station_count == len(DEMO_STATIONS)
    assert first.accepted_observation_count == first.generated_observation_count
    assert first.queued_observation_count == first.generated_observation_count
    assert repeated.accepted_observation_count == 0
    assert repeated.queued_observation_count == 0
    assert len(publisher.messages) == first_queue_size + later.accepted_observation_count
    assert later.accepted_observation_count == 0
    assert later.window_end == first.window_end


async def _empty_session() -> AsyncIterator[AsyncSession]:
    yield cast(AsyncSession, object())


@pytest.mark.asyncio
async def test_demo_seed_route_requires_enabled_flag_and_admin_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app.dependency_overrides[get_db_session] = _empty_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            monkeypatch.setattr(
                demo_router,
                "get_settings",
                lambda: Settings(
                    demo_data_enabled=True,
                    admin_api_key="a" * 40,
                    _env_file=None,
                ),
            )
            response = await client.post("/api/v1/demo/seed", headers={"X-Admin-Key": "wrong"})
            monkeypatch.setattr(
                demo_router,
                "get_settings",
                lambda: Settings(
                    demo_data_enabled=False,
                    admin_api_key="a" * 40,
                    _env_file=None,
                ),
            )
            disabled = await client.post(
                "/api/v1/demo/seed",
                headers={"X-Admin-Key": "a" * 40},
            )
            monkeypatch.setattr(
                demo_router,
                "get_settings",
                lambda: Settings(demo_data_enabled=True, _env_file=None),
            )
            unconfigured = await client.post(
                "/api/v1/demo/seed",
                headers={"X-Admin-Key": "a" * 40},
            )
        assert response.status_code == 401
        assert disabled.status_code == 404
        assert unconfigured.status_code == 503
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_demo_seed_route_returns_explicit_simulated_provenance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _SeedService:
        def __init__(self, *_args: object) -> None:
            pass

        async def seed(self) -> DemoSeedResponse:
            return DemoSeedResponse(
                dataset=DEMO_DATASET,
                simulated=True,
                station_count=8,
                generated_observation_count=576,
                accepted_observation_count=576,
                queued_observation_count=576,
                window_start=datetime(2026, 12, 28, tzinfo=UTC),
                window_end=datetime(2026, 12, 31, tzinfo=UTC),
            )

    app.dependency_overrides[get_db_session] = _empty_session
    monkeypatch.setattr(
        demo_router,
        "get_settings",
        lambda: Settings(
            demo_data_enabled=True,
            admin_api_key="a" * 40,
            _env_file=None,
        ),
    )
    monkeypatch.setattr(demo_router, "DemoDataService", _SeedService)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/v1/demo/seed",
                headers={"X-Admin-Key": "a" * 40},
            )
        assert response.status_code == 200
        assert response.json()["simulated"] is True
        assert response.json()["dataset"] == DEMO_DATASET
        assert response.json()["accepted_observation_count"] == 576
    finally:
        app.dependency_overrides.clear()
