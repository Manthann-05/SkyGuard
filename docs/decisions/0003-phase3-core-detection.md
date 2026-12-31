# ADR 0003: Phase 3 Core Detection (L0–L2), Streaming & Latency Architecture

- **Status:** Accepted
- **Date:** 2026-12-27

## Context
Phase 3 brings SkyGuard's first real-time end-to-end path online:
`POST /api/v1/observations` -> Redis Streams -> `skyguard-worker` (L0–L2) -> PostgreSQL/TimescaleDB (`verdicts`, `alerts`, `ingest_events`) -> Redis Pub/Sub -> `WS /api/v1/live` -> UI.

## Decisions
1. **Pure-Python stdlib core for L0–L2 in `skyguard-worker`:**
   - Implementing L0 (ingest), L1 (physics + monsoon RH saturation + resolution-aware persistence), and L2 (harmonic annual/24h/12h baseline + robust MAD-scaled residual scoring) in typed Python stdlib (`math`, `statistics`) keeps the worker container tiny, eliminates cold-start latency, and mirrors the exact logic we will port to browser JS (Phase 6) and ESP32 C++ (Phase 8).
   - **Deferred to Phase 4:** LightGBM lag model (L2 stage 2), 1D convolutional autoencoder (L3), spatial neighbour robust z-score (L4), calibrated LightGBM verdict fusion + TreeSHAP (L5), and Isolation Forest comparison baseline.
2. **Real-time L2 harmonic baseline bootstrap:**
   - Per-station harmonic coefficients (`intercept`, `annual`, `24h`, `12h` tropical pressure tide) are fitted cleanly via normal equations (ridge-regularized `7x7` Gaussian elimination in pure Python) when enough history exists (>= 48 observations), falling back safely to elevation-aware seasonal priors when cold-starting a brand-new station (lowered confidence, never forcing a false fault!).
   - Resolution-aware frozen detection counts enough readings to cover the configured elapsed duration; three hourly samples cover only two elapsed hours.
3. **Immutable ingest & idempotency:**
   - `POST /api/v1/observations` inserts new readings using `ON CONFLICT (station_id, ts) DO NOTHING RETURNING station_id, ts`.
   - Duplicate `(station_id, ts)` packets are never overwritten; instead they are quarantined in `ingest_events` with `event_code="DUPLICATE_PACKET"` and reported back in the HTTP response (`quarantined_count`).
   - Ingest locks station rows in stable ID order before reading their latest timestamps. Exact existing timestamps are duplicates; older non-duplicate timestamps are quarantined as `OUT_OF_ORDER_PACKET` and still sent to the worker for a corrupt verdict. New readings in one batch are sorted chronologically before insert.
   - Malformed/sentinel/out-of-order packets still pass through `ingest_events` auditing alongside `corrupt` verdicts so operators see data-quality faults without mutating raw history.
4. **Live WebSocket fan-out:**
   - The worker publishes finalized verdict JSON to Redis Pub/Sub channel `skyguard:live_verdicts`.
   - `WS /api/v1/live` subscribes per connection via `redis.asyncio` and streams JSON frames directly to clients with clean disconnect handling.
5. **Phase 1–2 audit gap closed:**
   - Add an `OpenAPI drift` check step into CI (verifying `packages/contracts/openapi.json` stays synced with FastAPI).
   - Note that PRD §5's `Isolation Forest` baseline comparison is explicitly scheduled alongside Phase 4 when `scikit-learn` is introduced.

## Live Verification Note
- Single-station end-to-end spike probe (`scripts/verify_live_latency.py`) measured **95.3 ms** from `POST /api/v1/observations` to `WS /api/v1/live` delivery (vs. `< 2000 ms` target). Full 500-station p95 and 5,000-station load tests remain Phase 8 targets.
