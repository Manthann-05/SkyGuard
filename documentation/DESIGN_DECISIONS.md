# Important Design & Technical Decisions

Detailed phase records live in [`decisions/`](decisions/). This index summarizes
the major choices without replacing their rationale.

## 1. Layered detection and immutable observations

**Decision:** Run deterministic ingest and physics checks before temporal, multivariate, spatial,
and verdict logic. Preserve raw readings; store imputations and verdicts separately.

**Rationale:** Fault evidence must not silently overwrite the observation being evaluated.

## 2. Simulated model training is explicitly identified

**Decision:** Label synthetic data and model outputs as simulated in artifacts and payloads.

**Rationale:** Reproducible simulation is useful for developing the pipeline but does not establish
real-world meteorological accuracy.

## 3. Station-scoped ingest credentials

**Decision:** Authenticate observation ingest with station-scoped random API keys; persist only
HMAC-SHA256 hashes protected by `API_KEY_PEPPER`.

**Rationale:** A leaked device credential should not authorize ingestion for arbitrary stations.
Production rejects the placeholder/short pepper.

## 4. ESP32 store-and-forward

**Decision:** Persist the same real timestamped reading locally and remove it only after HTTP 202.

**Rationale:** Network failures should not discard observations or generate fabricated success
responses. SPIFFS still has flash-wear and power-loss risks.

## 5. Hourly sampling for current edge L3

**Decision:** The current 24-point L3 model requires hourly observations; firmware enforces a
3600-second cadence until variable-cadence resampling is implemented and parity-tested.

**Rationale:** Feeding minute samples into a model calibrated on hourly windows would change its
time semantics and break parity.

## 6. Next.js, FastAPI, Redis, and TimescaleDB

**Decision:** Keep the browser UI, REST/WebSocket API, asynchronous pipeline worker, and time-series
storage as separate components.

**Rationale:** This follows the PRD pipeline and allows ingestion and inference to scale separately.

## 7. No UI gradients

**Decision:** Gradients are prohibited in the web UI and enforced with a repository check.

**Rationale:** Preserve the agreed visual system and prevent style drift.

## 8. Shared brand mark and light/dark theme

**Decision:** Use the supplied shield mark across the site, follow the system color preference by
default, and persist the user's explicit theme choice across all pages.

**Rationale:** Branding and readable contrast should stay consistent across the landing page,
replay, and operator dashboard.

See ADRs `0001` through `0011` for phase-level decisions and acceptance context.
