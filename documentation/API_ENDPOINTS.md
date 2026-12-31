# API Endpoints

SkyGuard's API is a FastAPI service. Routes are defined under `apps/api/src/skyguard_api/routers/`
and the checked-in OpenAPI contract is `packages/contracts/openapi.json`.

Base URL (local): `http://localhost:8000`

All REST routes use the `/api/v1` prefix.

---

## System and stations

| Method | Path                            | Description                                                      | Authentication |
| ------ | ------------------------------- | ---------------------------------------------------------------- | -------------- |
| GET    | `/healthz`                      | API and dependency health summary                                | None           |
| GET    | `/metrics`                      | Prometheus text-format process liveness metric                   | None           |
| GET    | `/stations`                     | List stations (`limit`, default 100, max 500)                    | None           |
| POST   | `/stations`                     | Register or update station metadata                              | Admin `X-Admin-Key` when configured |
| GET    | `/stations/{station_id}`        | Get station metadata                                             | None           |
| GET    | `/stations/{station_id}/series` | Read station observations and attached verdict/imputation fields | None           |
| GET    | `/models/current`               | Current model/version metadata                                   | None           |
| POST   | `/demo/seed`                    | Seed the explicitly enabled simulated demo network               | Admin `X-Admin-Key` |

`POST /stations` accepts station ID, name, latitude, longitude, elevation, cadence, pressure type,
optional region, and a `simulated` provenance flag. Its response is `201 Created`.

`POST /demo/seed` requires `DEMO_DATA_ENABLED=true` and a configured admin key. It creates eight
simulated stations and a deterministic 72-hour observation window, then sends newly stored
observations through Redis for normal worker processing. Repeat calls do not requeue stored
timestamps. The response includes generated, accepted, and queued counts and a `simulated` flag.
The operation does not run automatically during startup.

## Observation ingest

| Method | Path            | Description                                           | Authentication             |
| ------ | --------------- | ----------------------------------------------------- | -------------------------- |
| POST   | `/observations` | Validate and enqueue one or more station observations | Station-scoped `X-API-Key` |

The request body is `{"observations": [...]}`; each observation has a timezone-aware `ts`, station
ID, optional `t_c`, `p_hpa`, and `rh_pct`, `pressure_type`, `source`, and `simulated` flag. Batches
contain 1–1,000 observations. The active ingest key must be scoped to each submitted station.

Successful requests return `202 Accepted` with accepted/quarantined/queued counts, station IDs, and
the request receipt time. Missing or invalid keys return `401`; using a key for another station
returns `403`; schema validation errors return `422`.

## Verdicts, alerts, and sensor health

| Method | Path              | Description                                                                   |
| ------ | ----------------- | ----------------------------------------------------------------------------- |
| GET    | `/verdicts`       | List recent verdicts; optional `station_id`, `limit` (1–500)                  |
| GET    | `/alerts`         | Filter alerts by `status`, `station_id`, or `severity_level`; `limit` (1–500) |
| GET    | `/health/sensors` | List daily sensor-health rows; optional `station_id`, `limit` (1–1,000)       |

Station metadata and daily sensor-health responses include `simulated` provenance where relevant;
series points, verdicts, and alert verdicts carry the observation's simulation flag.

## Live verdict feed

| Protocol  | Path    | Description                                           |
| --------- | ------- | ----------------------------------------------------- |
| WebSocket | `/live` | Subscribe to verdict messages published through Redis |

Full WebSocket message details and all response schemas are available in the OpenAPI contract for
HTTP routes and in the worker pipeline payload definitions.

## Common behavior

- Timestamps must include a timezone offset; UTC is the storage convention.
- Pydantic validates request and response boundaries; invalid REST parameters commonly return
  `422 Unprocessable Entity`.
- Observation ingestion requires authentication. Other routes currently do not share that key
  requirement; deploy behind suitable network access controls.
- The source of truth is the running router/schema code. Regenerate the contract with
  `make contracts` after API schema changes.
