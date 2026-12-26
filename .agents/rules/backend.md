# Backend Rules (SkyGuard)

- **Layering:** `router -> service -> repository`. No direct database calls inside routers; no business logic inside schemas.
- **Validation & Typing:** Python 3.12 fully type-hinted (`mypy` strict-friendly), Pydantic v2 schemas at every boundary.
- **Database:** PostgreSQL + TimescaleDB with SQLAlchemy 2 and Alembic migrations. Raw `observations` are immutable — never UPDATE or DELETE raw readings; store imputations separately in `imputations`.
- **Quarantine:** Duplicate, out-of-order, and malformed ingest packets go to `ingest_events` so the `observations` hypertable can enforce `UNIQUE (station_id, ts)`.
- **Contracts:** FastAPI OpenAPI spec is the single source of truth; regenerate `packages/contracts/openapi.json` and TS types whenever routes or schemas change.
- **Observability & Time:** Structured JSON logs with `request_id`. Store timestamps in UTC; display in IST. Always include units in field names (`t_c`, `p_hpa`, `rh_pct`, `elevation_m`, `cadence_s`).
- **Security:** Hashed API keys per station, role checks (`viewer`, `operator`, `admin`), CORS allow-list, parameterized queries only, secrets exclusively via environment variables.
