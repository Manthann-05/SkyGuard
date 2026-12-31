"""Async SQLAlchemy 2 repository for stations, immutable observations, verdicts, and alerts."""

from datetime import datetime
from typing import Any

from sqlalchemy import desc, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from skyguard_api.models import (
    Alert,
    Imputation,
    IngestEvent,
    Observation,
    SensorHealth,
    Station,
    Verdict,
)
from skyguard_api.schemas.telemetry import ObservationIn, StationCreate


class TelemetryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_station(self, station_id: str) -> Station | None:
        stmt = select(Station).where(Station.id == station_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def upsert_station(self, payload: StationCreate) -> Station:
        stmt = (
            pg_insert(Station)
            .values(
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
            .on_conflict_do_update(
                index_elements=[Station.id],
                set_={
                    "name": payload.name,
                    "lat": payload.lat,
                    "lon": payload.lon,
                    "elevation_m": payload.elevation_m,
                    "cadence_s": payload.cadence_s,
                    "pressure_type": payload.pressure_type.value,
                    "region": payload.region,
                    "simulated": payload.simulated,
                },
            )
            .returning(Station)
        )
        station = (await self._session.execute(stmt)).scalar_one()
        await self._session.commit()
        return station

    async def get_observation_ingest_state(
        self,
        items: list[ObservationIn],
    ) -> tuple[dict[str, datetime], set[tuple[str, datetime]]]:
        """Lock target stations and read their latest and matching observation timestamps."""
        station_ids = sorted({item.station_id for item in items})
        await self._session.execute(
            select(Station.id)
            .where(Station.id.in_(station_ids))
            .order_by(Station.id)
            .with_for_update()
        )

        latest_stmt = (
            select(Observation.station_id, func.max(Observation.ts))
            .where(Observation.station_id.in_(station_ids))
            .group_by(Observation.station_id)
        )
        latest_rows = (await self._session.execute(latest_stmt)).all()
        latest = {str(station_id): ts for station_id, ts in latest_rows if ts is not None}

        observation_keys = {(item.station_id, item.ts) for item in items}
        existing_stmt = select(Observation.station_id, Observation.ts).where(
            tuple_(Observation.station_id, Observation.ts).in_(observation_keys)
        )
        existing_rows = (await self._session.execute(existing_stmt)).all()
        existing = {(str(station_id), ts) for station_id, ts in existing_rows}
        return latest, existing

    async def insert_observations_immutable(
        self,
        items: list[ObservationIn],
    ) -> tuple[list[ObservationIn], list[ObservationIn]]:
        """Insert only new (station_id, ts) observations; return (accepted, duplicates)."""
        accepted: list[ObservationIn] = []
        duplicates: list[ObservationIn] = []
        for item in items:
            stmt = (
                pg_insert(Observation)
                .values(
                    station_id=item.station_id,
                    ts=item.ts,
                    t_c=item.t_c,
                    p_hpa=item.p_hpa,
                    rh_pct=item.rh_pct,
                    pressure_type=item.pressure_type.value,
                    source=item.source,
                    simulated=item.simulated,
                )
                .on_conflict_do_nothing(index_elements=[Observation.station_id, Observation.ts])
                .returning(Observation.station_id)
            )
            inserted = (await self._session.execute(stmt)).scalar_one_or_none()
            if inserted is not None:
                accepted.append(item)
            else:
                duplicates.append(item)
        return accepted, duplicates

    async def record_ingest_event(
        self,
        *,
        station_id: str | None,
        ts: datetime | None,
        event_code: str,
        raw_payload: dict[str, Any],
        simulated: bool,
    ) -> None:
        self._session.add(
            IngestEvent(
                station_id=station_id,
                ts=ts,
                event_code=event_code,
                raw_payload=raw_payload,
                simulated=simulated,
            )
        )

    async def commit(self) -> None:
        await self._session.commit()

    async def list_series(
        self,
        station_id: str,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 240,
    ) -> tuple[list[Observation], dict[datetime, Verdict], dict[tuple[datetime, str], float]]:
        obs_stmt = select(Observation).where(Observation.station_id == station_id)
        if start is not None:
            obs_stmt = obs_stmt.where(Observation.ts >= start)
        if end is not None:
            obs_stmt = obs_stmt.where(Observation.ts <= end)
        obs_stmt = obs_stmt.order_by(desc(Observation.ts)).limit(limit)
        obs_rows = list((await self._session.execute(obs_stmt)).scalars().all())
        obs_rows.reverse()

        if not obs_rows:
            return [], {}, {}

        min_ts, max_ts = obs_rows[0].ts, obs_rows[-1].ts

        v_stmt = (
            select(Verdict)
            .where(Verdict.station_id == station_id, Verdict.ts >= min_ts, Verdict.ts <= max_ts)
            .order_by(Verdict.created_at)
        )
        verdicts: dict[datetime, Verdict] = {}
        for v in (await self._session.execute(v_stmt)).scalars().all():
            verdicts[v.ts] = v

        imp_stmt = select(Imputation).where(
            Imputation.station_id == station_id,
            Imputation.ts >= min_ts,
            Imputation.ts <= max_ts,
        )
        imputations: dict[tuple[datetime, str], float] = {}
        for imp in (await self._session.execute(imp_stmt)).scalars().all():
            imputations[(imp.ts, imp.parameter)] = imp.value

        return obs_rows, verdicts, imputations

    async def list_alerts(
        self,
        *,
        status: str | None = None,
        station_id: str | None = None,
        severity_level: str | None = None,
        limit: int = 100,
    ) -> list[tuple[Alert, Verdict]]:
        stmt = (
            select(Alert, Verdict)
            .join(Verdict, Alert.verdict_id == Verdict.id)
            .order_by(desc(Alert.opened_at))
            .limit(limit)
        )
        if status is not None:
            stmt = stmt.where(Alert.status == status)
        if station_id is not None:
            stmt = stmt.where(Verdict.station_id == station_id)
        if severity_level is not None:
            stmt = stmt.where(Verdict.severity_level == severity_level)
        rows = (await self._session.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows]

    async def list_verdicts(
        self,
        *,
        station_id: str | None = None,
        limit: int = 100,
    ) -> list[Verdict]:
        stmt = select(Verdict).order_by(desc(Verdict.ts), desc(Verdict.created_at)).limit(limit)
        if station_id is not None:
            stmt = stmt.where(Verdict.station_id == station_id)
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_sensor_health(
        self,
        *,
        station_id: str | None = None,
        limit: int = 200,
    ) -> list[SensorHealth]:
        stmt = (
            select(SensorHealth)
            .order_by(SensorHealth.score, desc(SensorHealth.day))
            .limit(limit)
        )
        if station_id is not None:
            stmt = stmt.where(SensorHealth.station_id == station_id)
        return list((await self._session.execute(stmt)).scalars().all())
