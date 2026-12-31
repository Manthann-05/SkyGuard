"""Service layer for observation ingestion, Redis Stream publishing, and queries."""

import json
from datetime import UTC, datetime
from typing import Protocol

from skyguard_api.config import get_settings
from skyguard_api.repositories.telemetry import TelemetryRepository
from skyguard_api.schemas.common import PressureType, SeverityLevel, StationResponse, VerdictClass
from skyguard_api.schemas.telemetry import (
    AlertItem,
    IngestResponse,
    ObservationIn,
    SensorHealthItem,
    SeriesPoint,
    StationCreate,
    StationSeriesResponse,
    VerdictItem,
)


class StreamPublisher(Protocol):
    async def publish(self, stream: str, fields: dict[str, str]) -> str: ...


class RedisStreamPublisher:
    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url

    async def publish(self, stream: str, fields: dict[str, str]) -> str:
        from redis.asyncio import Redis

        client = Redis.from_url(self._redis_url, decode_responses=True)
        try:
            msg_id = await client.xadd(stream, fields)  # type: ignore[arg-type]
            return str(msg_id)
        finally:
            await client.aclose()


def _verdict_to_item(verdict: object) -> VerdictItem:
    from skyguard_api.models import Verdict

    assert isinstance(verdict, Verdict)
    return VerdictItem(
        id=verdict.id,
        station_id=verdict.station_id,
        ts=verdict.ts,
        verdict_class=VerdictClass(verdict.verdict_class),
        confidence=verdict.confidence,
        severity_score=verdict.severity_score,
        severity_level=SeverityLevel(verdict.severity_level),
        parameters=list(verdict.parameters),
        layer_scores=dict(verdict.layer_scores),
        evidence=list(verdict.evidence),
        explanation=verdict.explanation,
        model_version=verdict.model_version,
        simulated=verdict.simulated,
        created_at=verdict.created_at,
    )


class TelemetryService:
    def __init__(
        self,
        repo: TelemetryRepository,
        publisher: StreamPublisher | None = None,
    ) -> None:
        self._repo = repo
        self._publisher = publisher

    async def register_station(self, payload: StationCreate) -> StationResponse:
        row = await self._repo.upsert_station(payload)
        return StationResponse.model_validate(row)

    async def get_station(self, station_id: str) -> StationResponse | None:
        row = await self._repo.get_station(station_id)
        if row is None:
            return None
        return StationResponse.model_validate(row)

    async def ingest_observations(self, items: list[ObservationIn]) -> IngestResponse:
        settings = get_settings()
        received_at = datetime.now(UTC)

        # Ensure every station exists before inserting into FK-constrained hypertable
        unique_station_ids = sorted({item.station_id for item in items})
        missing_stations: list[str] = []
        for sid in unique_station_ids:
            if await self._repo.get_station(sid) is None:
                missing_stations.append(sid)
        if missing_stations:
            raise LookupError(f"Unknown station_id(s): {', '.join(missing_stations)}")

        latest_by_station, existing_keys = await self._repo.get_observation_ingest_state(items)
        candidates: list[ObservationIn] = []
        duplicates: list[ObservationIn] = []
        out_of_order: list[ObservationIn] = []
        seen_keys: set[tuple[str, datetime]] = set()
        for item in items:
            key = (item.station_id, item.ts)
            if key in existing_keys or key in seen_keys:
                duplicates.append(item)
            else:
                seen_keys.add(key)
                if (
                    item.station_id in latest_by_station
                    and item.ts < latest_by_station[item.station_id]
                ):
                    out_of_order.append(item)
                else:
                    candidates.append(item)

        # A batch is one ingest operation; sort fresh readings so valid batches may arrive
        # in any order while late readings relative to stored history remain quarantined.
        candidates.sort(key=lambda item: (item.station_id, item.ts))
        accepted, raced_duplicates = await self._repo.insert_observations_immutable(candidates)
        duplicates.extend(raced_duplicates)

        for dup in duplicates:
            await self._repo.record_ingest_event(
                station_id=dup.station_id,
                ts=dup.ts,
                event_code="DUPLICATE_PACKET",
                raw_payload=dup.model_dump(mode="json"),
                simulated=dup.simulated,
            )
        for item in out_of_order:
            await self._repo.record_ingest_event(
                station_id=item.station_id,
                ts=item.ts,
                event_code="OUT_OF_ORDER_PACKET",
                raw_payload=item.model_dump(mode="json"),
                simulated=item.simulated,
            )

        await self._repo.commit()

        queued_count = 0
        if self._publisher is not None:
            for item in accepted:
                await self._publisher.publish(
                    settings.redis_stream_obs,
                    {
                        "payload": json.dumps(item.model_dump(mode="json")),
                        "is_duplicate": "false",
                        "ingested_at": received_at.isoformat(),
                    },
                )
                queued_count += 1
            for dup in duplicates:
                await self._publisher.publish(
                    settings.redis_stream_obs,
                    {
                        "payload": json.dumps(dup.model_dump(mode="json")),
                        "is_duplicate": "true",
                        "ingested_at": received_at.isoformat(),
                    },
                )
                queued_count += 1
            for item in out_of_order:
                await self._publisher.publish(
                    settings.redis_stream_obs,
                    {
                        "payload": json.dumps(item.model_dump(mode="json")),
                        "is_duplicate": "false",
                        "is_out_of_order": "true",
                        "ingested_at": received_at.isoformat(),
                    },
                )
                queued_count += 1

        return IngestResponse(
            accepted_count=len(accepted),
            quarantined_count=len(duplicates) + len(out_of_order),
            queued_count=queued_count,
            station_ids=unique_station_ids,
            request_received_at=received_at,
        )

    async def get_series(
        self,
        station_id: str,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 240,
    ) -> StationSeriesResponse:
        obs_rows, verdicts, imputations = await self._repo.list_series(
            station_id, start=start, end=end, limit=limit
        )
        points: list[SeriesPoint] = []
        for obs in obs_rows:
            verdict = verdicts.get(obs.ts)
            points.append(
                SeriesPoint(
                    ts=obs.ts,
                    t_c=obs.t_c,
                    p_hpa=obs.p_hpa,
                    rh_pct=obs.rh_pct,
                    pressure_type=PressureType(obs.pressure_type),
                    source=obs.source,
                    simulated=obs.simulated,
                    verdict_class=VerdictClass(verdict.verdict_class) if verdict else None,
                    confidence=verdict.confidence if verdict else None,
                    severity_level=SeverityLevel(verdict.severity_level) if verdict else None,
                    explanation=verdict.explanation if verdict else None,
                    imputed_t_c=imputations.get((obs.ts, "t_c")),
                    imputed_p_hpa=imputations.get((obs.ts, "p_hpa")),
                    imputed_rh_pct=imputations.get((obs.ts, "rh_pct")),
                )
            )
        return StationSeriesResponse(station_id=station_id, count=len(points), points=points)

    async def list_alerts(
        self,
        *,
        status: str | None = None,
        station_id: str | None = None,
        severity_level: str | None = None,
        limit: int = 100,
    ) -> list[AlertItem]:
        rows = await self._repo.list_alerts(
            status=status,
            station_id=station_id,
            severity_level=severity_level,
            limit=limit,
        )
        return [
            AlertItem(
                id=alert.id,
                verdict_id=alert.verdict_id,
                status=alert.status,
                opened_at=alert.opened_at,
                closed_at=alert.closed_at,
                verdict=_verdict_to_item(verdict),
            )
            for alert, verdict in rows
        ]

    async def list_verdicts(
        self,
        *,
        station_id: str | None = None,
        limit: int = 100,
    ) -> list[VerdictItem]:
        rows = await self._repo.list_verdicts(station_id=station_id, limit=limit)
        return [_verdict_to_item(v) for v in rows]

    async def list_sensor_health(
        self,
        *,
        station_id: str | None = None,
        limit: int = 200,
    ) -> list[SensorHealthItem]:
        rows = await self._repo.list_sensor_health(station_id=station_id, limit=limit)
        return [
            SensorHealthItem(
                station_id=r.station_id,
                parameter=r.parameter,
                day=r.day.isoformat(),
                score=r.score,
                drift_rate=r.drift_rate,
                days_to_oot_low=r.days_to_oot_low,
                days_to_oot_high=r.days_to_oot_high,
                simulated=r.simulated,
            )
            for r in rows
        ]
