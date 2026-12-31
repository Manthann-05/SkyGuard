"""Real-time Redis Streams worker executing SkyGuard L0–L5 cascade, health & imputation."""

import asyncio
import json
import logging
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from pydantic import model_validator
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
from skyguard_worker.pipeline.health import evaluate_sensor_health
from skyguard_worker.pipeline.imputation import ImputationEstimate
from skyguard_worker.pipeline.l2_temporal import StationHarmonicState, fit_harmonic_model
from skyguard_worker.pipeline.l3_multivariate import AutoencoderModel, load_autoencoder_json
from skyguard_worker.pipeline.l4_spatial import NeighbourResidual
from skyguard_worker.pipeline.l5_verdict import L5FusionModel, load_l5_model_json
from skyguard_worker.pipeline.models import ObservationInput, StationContext
from skyguard_worker.pipeline.runner import MODEL_VERSION_PHASE4, evaluate_with_imputations


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://skyguard:change-me-local-only@localhost:5432/skyguard"
    redis_url: str = "redis://localhost:6379/0"
    redis_stream_obs: str = "skyguard:observations"
    redis_channel_verdicts: str = "skyguard:live_verdicts"
    consumer_group: str = "skyguard-inference"
    consumer_name: str = "worker-1"
    history_window: int = 168  # 7 days of hourly readings
    block_ms: int = 1000
    worker_block_ms: int | None = None
    l3_model_path: str = "ml/artifacts/l3_autoencoder.json"
    l5_model_path: str = "ml/artifacts/l5_fusion.json"

    @model_validator(mode="after")
    def normalize_database_url(self) -> "WorkerSettings":
        url = self.database_url
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if url.startswith("postgresql+asyncpg://") and "?" in url:
            parts = urlsplit(url)
            params = []
            for k, v in parse_qsl(parts.query, keep_blank_values=True):
                if k == "channel_binding":
                    continue
                if k == "sslmode":
                    params.append(
                        ("ssl", "require" if v in {"require", "verify-ca", "verify-full"} else v)
                    )
                else:
                    params.append((k, v))
            url = urlunsplit(
                (parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment)
            )
        self.database_url = url
        return self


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
        (
            await session.execute(
                text(
                    "SELECT id, lat, lon, elevation_m, cadence_s, pressure_type "
                    "FROM stations WHERE id = :sid"
                ),
                {"sid": station_id},
            )
        )
        .mappings()
        .first()
    )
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
        (
            await session.execute(
                text(
                    "SELECT station_id, ts, t_c, p_hpa, rh_pct, pressure_type, source, simulated "
                    "FROM observations "
                    "WHERE station_id = :sid AND ts < :ts "
                    "ORDER BY ts DESC LIMIT :lim"
                ),
                {"sid": station_id, "ts": before_ts, "lim": limit},
            )
        )
        .mappings()
        .all()
    )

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


async def _load_neighbour_residuals(
    session: AsyncSession,
    station_id: str,
    target_ts: datetime,
    window_hours: int = 2,
) -> list[NeighbourResidual]:
    """Load latest observations from nearby stations and compute simple residuals."""
    lo_ts = target_ts - timedelta(hours=window_hours)
    hi_ts = target_ts + timedelta(hours=window_hours)
    rows = (
        (
            await session.execute(
                text(
                    "SELECT DISTINCT ON (s.id) s.id, s.lat, s.lon, s.elevation_m, "
                    "o.t_c, o.p_hpa, o.rh_pct, o.ts "
                    "FROM stations s "
                    "JOIN observations o ON o.station_id = s.id "
                    "WHERE s.id != :sid AND o.ts BETWEEN :lo AND :hi "
                    "ORDER BY s.id, ABS(EXTRACT(EPOCH FROM (o.ts - :ts))) ASC"
                ),
                {"sid": station_id, "lo": lo_ts, "hi": hi_ts, "ts": target_ts},
            )
        )
        .mappings()
        .all()
    )

    if not rows:
        return []

    neighbours: list[NeighbourResidual] = []
    for r in rows:
        nb_id = str(r["id"])
        nb_lon = float(r["lon"])
        hist_rows = (
            (
                await session.execute(
                    text(
                        "SELECT ts, t_c, p_hpa, rh_pct FROM observations "
                        "WHERE station_id = :sid AND ts < :ts "
                        "ORDER BY ts DESC LIMIT 72"
                    ),
                    {"sid": nb_id, "ts": r["ts"]},
                )
            )
            .mappings()
            .all()
        )
        if len(hist_rows) < 48:
            continue
        ts_list = [
            hr["ts"].astimezone(UTC) if hr["ts"].tzinfo else hr["ts"].replace(tzinfo=UTC)
            for hr in reversed(hist_rows)
        ]
        t_list = [
            float(hr["t_c"]) if hr["t_c"] is not None else float("nan")
            for hr in reversed(hist_rows)
        ]
        p_list = [
            float(hr["p_hpa"]) if hr["p_hpa"] is not None else float("nan")
            for hr in reversed(hist_rows)
        ]
        rh_list = [
            float(hr["rh_pct"]) if hr["rh_pct"] is not None else float("nan")
            for hr in reversed(hist_rows)
        ]

        res_map: dict[str, float] = {}
        t_m = fit_harmonic_model(ts_list, t_list, nb_lon, min_scale=1.2)
        p_m = fit_harmonic_model(ts_list, p_list, nb_lon, min_scale=1.0)
        rh_m = fit_harmonic_model(ts_list, rh_list, nb_lon, min_scale=4.0)
        obs_ts = r["ts"].astimezone(UTC) if r["ts"].tzinfo else r["ts"].replace(tzinfo=UTC)
        if t_m is not None and r["t_c"] is not None:
            res_map["t_c"] = float(r["t_c"]) - t_m.predict(obs_ts, nb_lon)
        if p_m is not None and r["p_hpa"] is not None:
            res_map["p_hpa"] = float(r["p_hpa"]) - p_m.predict(obs_ts, nb_lon)
        if rh_m is not None and r["rh_pct"] is not None:
            res_map["rh_pct"] = float(r["rh_pct"]) - rh_m.predict(obs_ts, nb_lon)
        if res_map:
            neighbours.append(
                NeighbourResidual(
                    station_id=nb_id,
                    lat=float(r["lat"]),
                    lon=nb_lon,
                    elevation_m=float(r["elevation_m"]),
                    residuals=res_map,
                )
            )
    return neighbours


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


async def _persist_verdict_and_side_effects(
    session: AsyncSession,
    verdict_json: dict[str, Any],
    raw_payload: dict[str, Any],
    imputations: dict[str, ImputationEstimate],
    *,
    station: StationContext,
    history: list[ObservationInput],
    harmonic_state: StationHarmonicState | None,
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

    # Persist non-destructive imputations beside raw observations
    obs_ts = datetime.fromisoformat(verdict_json["ts"])
    for param, est in imputations.items():
        await session.execute(
            text(
                "INSERT INTO imputations (id, station_id, ts, parameter, value, low, high, method) "
                "VALUES (CAST(:id AS uuid), :sid, :ts, :param, :val, :low, :high, :method) "
                "ON CONFLICT (station_id, ts, parameter) DO UPDATE SET "
                "value = EXCLUDED.value, low = EXCLUDED.low, high = EXCLUDED.high, "
                "method = EXCLUDED.method"
            ),
            {
                "id": str(uuid4()),
                "sid": verdict_json["station_id"],
                "ts": obs_ts,
                "param": param,
                "val": est.value,
                "low": est.low,
                "high": est.high,
                "method": est.method,
            },
        )

    # Refresh daily sensor_health snapshot when harmonic baseline is fitted
    if harmonic_state is not None and len(history) >= 48:
        obs_day = obs_ts.date()
        model_map = {
            "t_c": (harmonic_state.t_model, [h.t_c for h in history]),
            "p_hpa": (harmonic_state.p_model, [h.p_hpa for h in history]),
            "rh_pct": (harmonic_state.rh_model, [h.rh_pct for h in history]),
        }
        for param, (model, vals) in model_map.items():
            if model is None:
                continue
            res_list = [
                float(v) - model.predict(h.ts, station.lon)
                for h, v in zip(history, vals, strict=True)
                if v is not None
            ]
            flags = [abs(r) > 3.0 * model.residual_scale for r in res_list]
            health = evaluate_sensor_health(
                station.station_id,
                param,
                res_list,
                flags,
                baseline_sigma=model.residual_scale,
                cadence_s=station.cadence_s,
            )
            await session.execute(
                text(
                    "INSERT INTO sensor_health "
                    "(id, station_id, parameter, day, score, drift_rate, "
                    "days_to_oot_low, days_to_oot_high, simulated) "
                    "VALUES (CAST(:id AS uuid), :sid, :param, :day, :score, :drift, "
                    ":lo, :hi, :simulated) "
                    "ON CONFLICT (station_id, parameter, day) DO UPDATE SET "
                    "score = EXCLUDED.score, drift_rate = EXCLUDED.drift_rate, "
                    "days_to_oot_low = EXCLUDED.days_to_oot_low, "
                    "days_to_oot_high = EXCLUDED.days_to_oot_high, "
                    "simulated = EXCLUDED.simulated"
                ),
                {
                    "id": str(uuid4()),
                    "sid": station.station_id,
                    "param": param,
                    "day": obs_day,
                    "score": health.score,
                    "drift": health.drift_rate_per_day,
                    "lo": health.days_to_oot_low,
                    "hi": health.days_to_oot_high,
                    "simulated": any(h.simulated for h in history),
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
    *,
    ae_model: AutoencoderModel | None = None,
    l5_model: L5FusionModel | None = None,
) -> dict[str, Any] | None:
    """Process a single Redis Stream observation event through full L0–L5 cascade."""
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
        neighbours = await _load_neighbour_residuals(session, obs.station_id, obs.ts)
        verdict, imputations = evaluate_with_imputations(
            obs,
            history,
            station,
            harmonic_state=harmonic_state,
            ae_model=ae_model,
            neighbours=neighbours,
            l5_model=l5_model,
            model_version=MODEL_VERSION_PHASE4,
        )
        payload = verdict.to_json_dict()
        if imputations:
            payload["corrected"] = {
                p: {
                    "value": est.value,
                    "interval": [est.low, est.high],
                    "method": est.method,
                }
                for p, est in imputations.items()
            }
        verdict_id, alert_id = await _persist_verdict_and_side_effects(
            session,
            payload,
            raw_data,
            imputations,
            station=station,
            history=history,
            harmonic_state=harmonic_state,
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
    ae_model = load_autoencoder_json(Path(settings.l3_model_path))
    l5_model = load_l5_model_json(Path(settings.l5_model_path))

    engine: AsyncEngine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    client: Redis = Redis.from_url(settings.redis_url, decode_responses=True)

    _log(
        "INFO",
        f"SkyGuard worker started layers={','.join(PIPELINE_LAYERS)} "
        f"stream={settings.redis_stream_obs} model={MODEL_VERSION_PHASE4} "
        f"l3_loaded={ae_model is not None} l5_loaded={l5_model is not None}",
    )

    try:
        effective_block_ms = (
            settings.worker_block_ms if settings.worker_block_ms is not None else settings.block_ms
        )
        await _ensure_consumer_group(client, settings.redis_stream_obs, settings.consumer_group)
        while True:
            try:
                entries: Any = await client.xreadgroup(
                    groupname=settings.consumer_group,
                    consumername=settings.consumer_name,
                    streams={settings.redis_stream_obs: ">"},
                    count=32,
                    block=effective_block_ms,
                )
                if not entries:
                    continue
                for _stream_name, messages in entries:
                    for msg_id, fields in messages:
                        str_fields = {str(k): str(v) for k, v in dict(fields).items()}
                        try:
                            res = await process_stream_message(
                                str_fields,
                                session_factory,
                                client,
                                settings,
                                ae_model=ae_model,
                                l5_model=l5_model,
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
