from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from skyguard_api.main import app
from skyguard_api.models import Alert, Observation, Station, Verdict
from skyguard_api.routers.telemetry import get_telemetry_service
from skyguard_api.schemas.telemetry import ObservationIn, StationCreate
from skyguard_api.services.telemetry import TelemetryService


class _FakePublisher:
    def __init__(self) -> None:
        self.published: list[tuple[str, dict[str, str]]] = []

    async def publish(self, stream: str, fields: dict[str, str]) -> str:
        self.published.append((stream, fields))
        return "1-0"


class _FakeTelemetryRepo:
    def __init__(self) -> None:
        self.stations: dict[str, Station] = {
            "IND-DEL-SAFD": Station(
                id="IND-DEL-SAFD",
                name="Safdarjung",
                lat=28.5844,
                lon=77.2058,
                elevation_m=216.0,
                cadence_s=3600,
                pressure_type="station",
                region="plains",
            )
        }
        self.obs: dict[tuple[str, datetime], Observation] = {}
        self.quarantined: list[dict[str, Any]] = []

    async def get_station(self, station_id: str) -> Station | None:
        return self.stations.get(station_id)

    async def upsert_station(self, payload: StationCreate) -> Station:
        st = Station(
            id=payload.id,
            name=payload.name,
            lat=payload.lat,
            lon=payload.lon,
            elevation_m=payload.elevation_m,
            cadence_s=payload.cadence_s,
            pressure_type=payload.pressure_type.value,
            region=payload.region,
        )
        self.stations[payload.id] = st
        return st

    async def insert_observations_immutable(
        self, items: list[ObservationIn]
    ) -> tuple[list[ObservationIn], list[ObservationIn]]:
        accepted: list[ObservationIn] = []
        dups: list[ObservationIn] = []
        for item in items:
            key = (item.station_id, item.ts)
            if key in self.obs:
                dups.append(item)
            else:
                self.obs[key] = Observation(
                    station_id=item.station_id,
                    ts=item.ts,
                    t_c=item.t_c,
                    p_hpa=item.p_hpa,
                    rh_pct=item.rh_pct,
                    pressure_type=item.pressure_type.value,
                    source=item.source,
                    simulated=item.simulated,
                )
                accepted.append(item)
        return accepted, dups

    async def record_ingest_event(self, **kwargs: Any) -> None:
        self.quarantined.append(kwargs)

    async def commit(self) -> None:
        return None

    async def list_series(
        self, station_id: str, **kwargs: Any
    ) -> tuple[list[Observation], dict[datetime, Verdict], dict[tuple[datetime, str], float]]:
        rows = [v for (sid, _ts), v in self.obs.items() if sid == station_id]
        rows.sort(key=lambda r: r.ts)
        return rows, {}, {}

    async def list_alerts(self, **kwargs: Any) -> list[tuple[Alert, Verdict]]:
        vid = uuid4()
        v = Verdict(
            id=vid,
            station_id="IND-DEL-SAFD",
            ts=datetime(2024, 5, 29, 9, 0, tzinfo=UTC),
            verdict_class="spike",
            confidence=0.91,
            severity_score=5.4,
            severity_level="critical",
            parameters=["t_c"],
            layer_scores={"L0": 0.0, "L1": 0.91, "L2": 0.0},
            evidence=[{"layer": "L1", "code": "ROC_TEMP_SPIKE", "value": 18.0}],
            explanation="Temperature jumped sharply beyond expected physical or temporal limits.",
            model_version="2026.12.p3-l0l2",
            simulated=True,
            created_at=datetime(2024, 5, 29, 9, 0, tzinfo=UTC),
        )
        a = Alert(
            id=uuid4(),
            verdict_id=vid,
            status="open",
            opened_at=datetime(2024, 5, 29, 9, 0, tzinfo=UTC),
        )
        return [(a, v)]

    async def list_verdicts(self, **kwargs: Any) -> list[Verdict]:
        return [pair[1] for pair in await self.list_alerts()]


@pytest.fixture
async def telemetry_client() -> AsyncIterator[
    tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher]
]:
    repo = _FakeTelemetryRepo()
    pub = _FakePublisher()
    app.dependency_overrides[get_telemetry_service] = lambda: TelemetryService(
        repo, publisher=pub  # type: ignore[arg-type]
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, repo, pub
    app.dependency_overrides.clear()


async def test_ingest_idempotent_and_preserves_raw(
    telemetry_client: tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher],
) -> None:
    ac, repo, pub = telemetry_client
    payload = {
        "observations": [
            {
                "station_id": "IND-DEL-SAFD",
                "ts": "2024-05-29T09:00:00Z",
                "t_c": 48.0,
                "p_hpa": 982.5,
                "rh_pct": 22.0,
                "simulated": True,
            }
        ]
    }
    first = await ac.post("/api/v1/observations", json=payload)
    assert first.status_code == 202
    assert first.json()["accepted_count"] == 1
    assert first.json()["quarantined_count"] == 0
    assert len(pub.published) == 1

    # Attempt duplicate overwrite with altered temperature
    dup_payload = {
        "observations": [{**payload["observations"][0], "t_c": 12.0}]
    }
    second = await ac.post("/api/v1/observations", json=dup_payload)
    assert second.status_code == 202
    assert second.json()["accepted_count"] == 0
    assert second.json()["quarantined_count"] == 1
    assert len(repo.quarantined) == 1
    # Raw value remains 48.0
    series = await ac.get("/api/v1/stations/IND-DEL-SAFD/series")
    assert series.status_code == 200
    assert series.json()["points"][0]["t_c"] == 48.0


async def test_ingest_rejects_unknown_station_and_naive_ts(
    telemetry_client: tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher],
) -> None:
    ac, _repo, _pub = telemetry_client
    missing = await ac.post(
        "/api/v1/observations",
        json={
            "observations": [
                {"station_id": "IND-NOPE-00", "ts": "2024-05-29T09:00:00Z", "t_c": 30.0}
            ]
        },
    )
    assert missing.status_code == 404

    naive = await ac.post(
        "/api/v1/observations",
        json={
            "observations": [
                {"station_id": "IND-DEL-SAFD", "ts": "2024-05-29T09:00:00", "t_c": 30.0}
            ]
        },
    )
    assert naive.status_code == 422


async def test_alerts_and_verdicts_contracts(
    telemetry_client: tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher],
) -> None:
    ac, _repo, _pub = telemetry_client
    alerts = await ac.get("/api/v1/alerts")
    assert alerts.status_code == 200
    assert alerts.json()[0]["verdict"]["class"] == "spike"
    assert alerts.json()[0]["verdict"]["simulated"] is True

    verdicts = await ac.get("/api/v1/verdicts")
    assert verdicts.status_code == 200
    assert verdicts.json()[0]["severity_level"] == "critical"
