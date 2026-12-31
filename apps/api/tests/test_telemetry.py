import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from skyguard_api.main import app
from skyguard_api.models import Alert, Observation, Station, Verdict
from skyguard_api.routers.telemetry import get_ingest_api_key, get_telemetry_service
from skyguard_api.schemas.telemetry import ObservationIn, StationCreate
from skyguard_api.services.api_keys import IngestKeyIdentity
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
                simulated=False,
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
            simulated=payload.simulated,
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

    async def get_observation_ingest_state(
        self, items: list[ObservationIn]
    ) -> tuple[dict[str, datetime], set[tuple[str, datetime]]]:
        latest: dict[str, datetime] = {}
        for station_id, ts in self.obs:
            if station_id not in latest or ts > latest[station_id]:
                latest[station_id] = ts
        keys = {(item.station_id, item.ts) for item in items}
        return latest, keys.intersection(self.obs)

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

    async def list_sensor_health(self, **kwargs: Any) -> list[Any]:
        from datetime import date

        from skyguard_api.models import SensorHealth

        return [
            SensorHealth(
                id=uuid4(),
                station_id="IND-DEL-SAFD",
                parameter="t_c",
                day=date(2024, 5, 29),
                score=86.4,
                drift_rate=0.102,
                days_to_oot_low=18,
                days_to_oot_high=26,
                simulated=False,
            )
        ]


@pytest.fixture
async def telemetry_client() -> AsyncIterator[
    tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher]
]:
    repo = _FakeTelemetryRepo()
    pub = _FakePublisher()
    app.dependency_overrides[get_telemetry_service] = lambda: TelemetryService(
        repo, publisher=pub  # type: ignore[arg-type]
    )
    app.dependency_overrides[get_ingest_api_key] = lambda: IngestKeyIdentity(
        key_id=uuid4(),
        station_id="IND-DEL-SAFD",
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, repo, pub
    app.dependency_overrides.clear()


async def test_ingest_requires_station_api_key(
    telemetry_client: tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher],
) -> None:
    ac, _repo, _pub = telemetry_client
    app.dependency_overrides.pop(get_ingest_api_key)
    response = await ac.post(
        "/api/v1/observations",
        json={
            "observations": [
                {"station_id": "IND-DEL-SAFD", "ts": "2024-05-29T09:00:00Z", "t_c": 30.0}
            ]
        },
    )
    assert response.status_code == 401


async def test_ingest_key_cannot_write_another_station(
    telemetry_client: tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher],
) -> None:
    ac, repo, _pub = telemetry_client
    response = await ac.post(
        "/api/v1/observations",
        json={
            "observations": [
                {"station_id": "IND-OTHER-01", "ts": "2024-05-29T09:00:00Z", "t_c": 30.0}
            ]
        },
    )
    assert response.status_code == 403
    assert not repo.obs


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
    app.dependency_overrides[get_ingest_api_key] = lambda: IngestKeyIdentity(
        key_id=uuid4(),
        station_id="IND-NOPE-00",
    )
    missing = await ac.post(
        "/api/v1/observations",
        json={
            "observations": [
                {"station_id": "IND-NOPE-00", "ts": "2024-05-29T09:00:00Z", "t_c": 30.0}
            ]
        },
    )
    assert missing.status_code == 404

    app.dependency_overrides[get_ingest_api_key] = lambda: IngestKeyIdentity(
        key_id=uuid4(),
        station_id="IND-DEL-SAFD",
    )
    naive = await ac.post(
        "/api/v1/observations",
        json={
            "observations": [
                {"station_id": "IND-DEL-SAFD", "ts": "2024-05-29T09:00:00", "t_c": 30.0}
            ]
        },
    )
    assert naive.status_code == 422


async def test_ingest_quarantines_out_of_order_without_storing_raw(
    telemetry_client: tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher],
) -> None:
    ac, repo, pub = telemetry_client
    latest = datetime(2024, 5, 29, 10, 0, tzinfo=UTC)
    repo.obs[("IND-DEL-SAFD", latest)] = Observation(
        station_id="IND-DEL-SAFD",
        ts=latest,
        t_c=35.0,
        p_hpa=982.0,
        rh_pct=45.0,
        pressure_type="station",
        source="api",
        simulated=False,
    )

    response = await ac.post(
        "/api/v1/observations",
        json={
            "observations": [
                {
                    "station_id": "IND-DEL-SAFD",
                    "ts": "2024-05-29T09:00:00Z",
                    "t_c": 34.0,
                    "p_hpa": 982.1,
                    "rh_pct": 46.0,
                }
            ]
        },
    )

    assert response.status_code == 202
    assert response.json()["accepted_count"] == 0
    assert response.json()["quarantined_count"] == 1
    assert response.json()["queued_count"] == 1
    assert len(repo.obs) == 1
    assert repo.quarantined[0]["event_code"] == "OUT_OF_ORDER_PACKET"
    assert pub.published[0][1]["is_out_of_order"] == "true"


async def test_ingest_sorts_new_observations_in_batch_before_insert(
    telemetry_client: tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher],
) -> None:
    ac, repo, pub = telemetry_client
    earlier = datetime(2024, 5, 29, 9, 0, tzinfo=UTC)
    later = earlier + timedelta(hours=1)
    response = await ac.post(
        "/api/v1/observations",
        json={
            "observations": [
                {
                    "station_id": "IND-DEL-SAFD",
                    "ts": later.isoformat(),
                    "t_c": 35.0,
                    "p_hpa": 982.0,
                    "rh_pct": 45.0,
                },
                {
                    "station_id": "IND-DEL-SAFD",
                    "ts": earlier.isoformat(),
                    "t_c": 34.0,
                    "p_hpa": 982.1,
                    "rh_pct": 46.0,
                },
            ]
        },
    )

    assert response.status_code == 202
    assert response.json()["accepted_count"] == 2
    assert response.json()["quarantined_count"] == 0
    assert [ts for _station_id, ts in repo.obs] == [earlier, later]
    assert [json.loads(fields["payload"])["ts"] for _, fields in pub.published] == [
        earlier.isoformat().replace("+00:00", "Z"),
        later.isoformat().replace("+00:00", "Z"),
    ]


async def test_ingest_quarantines_duplicate_timestamps_within_batch(
    telemetry_client: tuple[AsyncClient, _FakeTelemetryRepo, _FakePublisher],
) -> None:
    ac, repo, pub = telemetry_client
    observation = {
        "station_id": "IND-DEL-SAFD",
        "ts": "2024-05-29T09:00:00Z",
        "t_c": 34.0,
        "p_hpa": 982.1,
        "rh_pct": 46.0,
    }

    response = await ac.post(
        "/api/v1/observations",
        json={"observations": [observation, {**observation, "t_c": 35.0}]},
    )

    assert response.status_code == 202
    assert response.json()["accepted_count"] == 1
    assert response.json()["quarantined_count"] == 1
    assert len(repo.obs) == 1
    assert repo.quarantined[0]["event_code"] == "DUPLICATE_PACKET"
    assert [fields["is_duplicate"] for _, fields in pub.published] == ["false", "true"]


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

    health = await ac.get("/api/v1/health/sensors")
    assert health.status_code == 200
    assert health.json()[0]["score"] == 86.4
    assert health.json()[0]["days_to_oot_low"] == 18
