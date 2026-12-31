# Database Schema & Details

**Database:** PostgreSQL 16 with TimescaleDB
**ORM/migrations:** SQLAlchemy 2, asyncpg, and Alembic
**Schema source:** `apps/api/src/skyguard_api/models/entities.py` and the Alembic migrations under
`apps/api/alembic/versions/`

---

## Tables

### `stations`

Station ID (primary key), name, latitude, longitude, elevation, cadence in seconds, pressure type,
optional region, and creation timestamp.
The `simulated` flag identifies stations created for a simulated dataset.

### `observations`

Immutable raw readings with station ID and timestamp as a composite primary key. Stores receive
time, temperature (`t_c`), pressure (`p_hpa`), relative humidity (`rh_pct`), pressure type, source,
and the simulated-data flag. A unique constraint prevents duplicate `(station_id, ts)` pairs; the
table is converted to a TimescaleDB hypertable partitioned on `ts`.

Do not update or delete raw readings as part of anomaly handling. Store estimates in `imputations`.

### `ingest_events`

Quarantine/audit records for ingest packets that cannot be accepted as ordinary observations. Fields
include station ID, packet timestamp, received time, event code, raw JSON payload, and simulation
flag.

### `verdicts`

One derived result per pipeline evaluation: station and timestamp, class, confidence, numeric and
categorical severity, affected parameters, layer scores, evidence, explanation, model version,
simulation flag, and creation time.

### `imputations`

Stores estimated value, low/high interval, method, station, timestamp, and parameter. A uniqueness
constraint applies to `(station_id, ts, parameter)`.

### `alerts`

Alert lifecycle state linked to a verdict, including status, opened time, and optional closed time.

### `sensor_health`

Daily per-station/per-parameter health score, optional drift rate, and estimated days to lower/upper
out-of-tolerance limits, plus a `simulated` provenance flag. The station, parameter, and day tuple
is unique.

### `api_keys`

Key name, HMAC-SHA256 hash, role, optional station scope, active state, and creation time. Raw
station secrets are shown only during provisioning and are not persisted.

### `users`, `feedback`, and `audit_log`

The initial schema also includes user identity/role records, feedback linked to alerts and optional
users, and append-style audit entries with actor, action, target, JSON details, and timestamp.

---

## Relationships and indexes

- Observation, verdict, imputation, sensor-health, and API-key records reference stations where
  applicable.
- Alerts reference verdicts; feedback references alerts and optionally users.
- Time-series queries have station/timestamp indexes. Ingest quarantine, alert status, verdict, and
  audit-log lookup indexes are also defined in the initial migration.
- JSON/JSONB columns hold evidence, layer scores, raw quarantined payloads, and audit details.

## Migrations

Alembic migrations live under `apps/api/alembic/versions/`. The API container runs
`alembic upgrade head` before starting Uvicorn. For local migration commands, run from
`apps/api/` with the project environment and `DATABASE_URL` configured:

```powershell
uv run alembic upgrade head
```

The initial migration creates the TimescaleDB extension and hypertable. Use a PostgreSQL instance
with TimescaleDB installed; plain PostgreSQL without the extension is not sufficient for this
migration.
