"""Real-time Redis Streams worker executing SkyGuard L0–L2 cascade."""

import asyncio
import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from skyguard_worker.pipeline import PIPELINE_LAYERS
from skyguard_worker.pipeline.l2_temporal import StationHarmonicState, fit_harmonic_model
from skyguard_worker.pipeline.models import ObservationInput, StationContext
from skyguard_worker.pipeline.runner import MODEL_VERSION_PHASE3, evaluate_observation


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://skyguard:change-me-local-only@localhost:5432/skyguard"
    redis_url: str = "redis://localhost:6379/0"
    redis_stream_obs: str = "skyguard:observations"
    redis_channel_verdicts: str = "skyguard:live_verdicts"
    consumer_group: str = "skyguard-inference"
    consumer_name: str = "worker-1"
    history_window: int = 168  # 7 days of hourly readings for harmonic fitting & persistence
    block_ms: int = 1000


def _log(level: str, message: str, **extra: Any) -> None:
    payload: dict[str, Any] = {
        "ts": datetime.now(UTC).isoformat(),
        "level": level,
        "logger": "skyguard_worker",
        "message": message,
        **extra,
    }
    print(json.dumps(payload), file=sys.stdout, flush=True)


def _parse_obs_payload(
    raw_json: str,
    *,
    is_duplicate: bool,
    is_out_of_order: bool = False,
) -> ObservationInput:
    data = json.loads(raw_json)
    ts_raw = str(data["ts"]).replace("Z", "+00:00")
    ts = datetime.fromisoformat(ts_raw)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ObservationInput(
        station_id=str(data["station_id"]),
        ts=ts.astimezone(UTC),
        t_c=float(data["t_c"]) if data.get("t_c") is not None else None,
        p_hpa=float(data["p_hpa"]) if data.get("p_hpa") is not None else None,
        rh_pct=float(data["rh_pct"]) if data.get("rh_pct") is not None else None,
        pressure_type=str(data.get("pressure_type", "station")),
        source=str(data.get("source", "api")),
        simulated=bool(data.get("simulated", False)),
        is_duplicate=is_duplicate,
        is_out_of_order=is_out_of_order,
    )


async def _load_station_and_history(
    session: AsyncSession,
    station_id: str,
    before_ts: datetime,
    limit: int,
) -> tuple[StationContext | None, list[ObservationInput]]:
    st_row = (
        await session.execute(
            text(
                "SELECT id, lat, lon, elevation_m, cadence_s, pressure_type "
                "FROM stations WHERE id = :sid"
            ),
            {"sid": station_id},
        )
    ).mappings().first()
    if st_row is None:
        return None, []

    station = StationContext(
        station_id=str(st_row["id"]),
        lat=float(st_row["lat"]),
        lon=float(st_row["lon"]),
        elevation_m=float(st_row["elevation_m"]),
        cadence_s=int(st_row["cadence_s"]),
        pressure_type=str(st_row["pressure_type"]),
    )

    hist_rows = (
        await session.execute(
            text(
                "SELECT station_id, ts, t_c, p_hpa, rh_pct, pressure_type, source, simulated "
                "FROM observations "
                "WHERE station_id = :sid AND ts < :ts "
                "ORDER BY ts DESC LIMIT :lim"
            ),
            {"sid": station_id, "ts": before_ts, "lim": limit},
        )
    ).mappings().all()

    history = [
        ObservationInput(
            station_id=str(r["station_id"]),
            ts=r["ts"].astimezone(UTC) if r["ts"].tzinfo else r["ts"].replace(tzinfo=UTC),
            t_c=float(r["t_c"]) if r["t_c"] is not None else None,
            p_hpa=float(r["p_hpa"]) if r["p_hpa"] is not None else None,
            rh_pct=float(r["rh_pct"]) if r["rh_pct"] is not None else None,
            pressure_type=str(r["pressure_type"]),
            source=str(r["source"]),
            simulated=bool(r["simulated"]),
        )
        for r in reversed(hist_rows)
    ]
    return station, history


def _fit_state_from_history(
    history: list[ObservationInput],
    lon: float,
) -> StationHarmonicState | None:
    if len(history) < 48:
        return None
    ts_list = [h.ts for h in history]
    t_vals = [h.t_c if h.t_c is not None else float("nan") for h in history]
    p_vals = [h.p_hpa if h.p_hpa is not None else float("nan") for h in history]
    rh_vals = [h.rh_pct if h.rh_pct is not None else float("nan") for h in history]
    return StationHarmonicState(
        t_model=fit_harmonic_model(ts_list, t_vals, lon, min_scale=1.2),
        p_model=fit_harmonic_model(ts_list, p_vals, lon, min_scale=1.0),
        rh_model=fit_harmonic_model(ts_list, rh_vals, lon, min_scale=4.0),
    )


async def _persist_verdict(
    session: AsyncSession,
    verdict_json: dict[str, Any],
    raw_payload: dict[str, Any],
    *,
    is_anomaly: bool,
) -> tuple[str, str | None]:
    verdict_id = str(uuid4())
    await session.execute(
        text(
            "INSERT INTO verdicts ("
            "id, station_id, ts, class, confidence, severity_score, severity_level, "
            "parameters, layer_scores, evidence, explanation, model_version, simulated"
            ") VALUES ("
            "CAST(:id AS uuid), :station_id, :ts, :cls, :confidence, :severity_score, "
            ":severity_level, CAST(:parameters AS jsonb), CAST(:layer_scores AS jsonb), "
            "CAST(:evidence AS jsonb), :explanation, :model_version, :simulated"
            ")"
        ),
        {
            "id": verdict_id,
            "station_id": verdict_json["station_id"],
            "ts": datetime.fromisoformat(verdict_json["ts"]),
            "cls": verdict_json["class"],
            "confidence": verdict_json["confidence"],
            "severity_score": verdict_json["severity_score"],
            "severity_level": verdict_json["severity_level"],
            "parameters": json.dumps(verdict_json["parameters"]),
            "layer_scores": json.dumps(verdict_json["layer_scores"]),
            "evidence": json.dumps(verdict_json["evidence"]),
            "explanation": verdict_json["explanation"],
            "model_version": verdict_json["model_version"],
            "simulated": verdict_json["simulated"],
        },
    )

    if verdict_json["class"] == "corrupt":
        audit_codes = {
            str(evidence["code"])
            for evidence in verdict_json["evidence"]
            if evidence.get("layer") in {"L0", "L1"}
            and evidence.get("code") not in {"DUPLICATE_PACKET", "OUT_OF_ORDER_PACKET"}
        }
        for event_code in sorted(audit_codes):
            await session.execute(
                text(
                    "INSERT INTO ingest_events "
                    "(id, station_id, ts, event_code, raw_payload, simulated) "
                    "VALUES (CAST(:id AS uuid), :station_id, :ts, :event_code, "
                    "CAST(:raw_payload AS jsonb), :simulated)"
                ),
                {
                    "id": str(uuid4()),
                    "station_id": verdict_json["station_id"],
                    "ts": datetime.fromisoformat(verdict_json["ts"]),
                    "event_code": event_code,
                    "raw_payload": json.dumps(raw_payload),
                    "simulated": verdict_json["simulated"],
                },
            )

    alert_id: str | None = None
    if is_anomaly:
        alert_id = str(uuid4())
        await session.execute(
            text(
                "INSERT INTO alerts (id, verdict_id, status) "
                "VALUES (CAST(:id AS uuid), CAST(:vid AS uuid), 'open')"
            ),
            {"id": alert_id, "vid": verdict_id},
        )
    await session.commit()
    return verdict_id, alert_id


async def process_stream_message(
    fields: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    redis_client: Redis,
    settings: WorkerSettings,
) -> dict[str, Any] | None:
    """Process a single Redis Stream observation event through L0–L2."""
    raw_payload = fields.get("payload")
    if not raw_payload:
        return None
    is_duplicate = fields.get("is_duplicate", "false").lower() == "true"
    is_out_of_order = fields.get("is_out_of_order", "false").lower() == "true"
    raw_data = json.loads(raw_payload)
    obs = _parse_obs_payload(
        raw_payload,
        is_duplicate=is_duplicate,
        is_out_of_order=is_out_of_order,
    )

    async with session_factory() as session:
        station, history = await _load_station_and_history(
            session, obs.station_id, obs.ts, settings.history_window
        )
        if station is None:
            _log("WARNING", "Skipping unknown station", station_id=obs.station_id)
            return None

        harmonic_state = _fit_state_from_history(history, station.lon)
        verdict = evaluate_observation(
            obs,
            history,
            station,
            harmonic_state=harmonic_state,
            model_version=MODEL_VERSION_PHASE3,
        )
        payload = verdict.to_json_dict()
        verdict_id, alert_id = await _persist_verdict(
            session,
            payload,
            raw_data,
            is_anomaly=verdict.is_anomaly,
        )
        payload["verdict_id"] = verdict_id
        payload["alert_id"] = alert_id
        if "ingested_at" in fields:
            payload["ingested_at"] = fields["ingested_at"]

    await redis_client.publish(settings.redis_channel_verdicts, json.dumps(payload))
    return payload


async def _ensure_consumer_group(client: Redis, stream: str, group: str) -> None:
    try:
        await client.xgroup_create(stream, group, id="0", mkstream=True)
    except Exception as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def run_worker() -> None:
    settings = WorkerSettings()
    engine: AsyncEngine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    client: Redis = Redis.from_url(settings.redis_url, decode_responses=True)

    _log(
        "INFO",
        f"SkyGuard worker started layers={','.join(PIPELINE_LAYERS[:3])} "
        f"stream={settings.redis_stream_obs} model={MODEL_VERSION_PHASE3}",
    )

    try:
        await _ensure_consumer_group(client, settings.redis_stream_obs, settings.consumer_group)
        while True:
            try:
                entries: Any = await client.xreadgroup(
                    groupname=settings.consumer_group,
                    consumername=settings.consumer_name,
                    streams={settings.redis_stream_obs: ">"},
                    count=32,
                    block=settings.block_ms,
                )
                if not entries:
                    continue
                for _stream_name, messages in entries:
                    for msg_id, fields in messages:
                        str_fields = {str(k): str(v) for k, v in dict(fields).items()}
                        try:
                            res = await process_stream_message(
                                str_fields, session_factory, client, settings
                            )
                            await client.xack(
                                settings.redis_stream_obs, settings.consumer_group, msg_id
                            )
                            if res is not None and res.get("is_anomaly"):
                                _log(
                                    "INFO",
                                    "Anomaly verdict emitted",
                                    station_id=res["station_id"],
                                    verdict_class=res["class"],
                                    severity=res["severity_level"],
                                    alert_id=res.get("alert_id"),
                                )
                        except Exception as exc:
                            _log(
                                "ERROR",
                                f"Failed processing message {msg_id}: {exc}",
                            )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _log("WARNING", f"Worker stream loop error: {exc}")
                await asyncio.sleep(1.0)
    finally:
        await client.aclose()
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
