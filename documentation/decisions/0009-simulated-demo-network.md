# ADR 0009: Explicit Simulated Demo Network

- **Status:** Accepted
- **Date:** 2026-12-31

## Context

The UI needs data across its API-backed pages so visitors can exercise the station, console,
health, alert and replay flows. Real station observations are not available in the demo
environment, and simulated readings must not be presented as measured data.

## Decisions

1. Add an explicit `DEMO_DATA_ENABLED` gate and an admin-key-protected `POST /api/v1/demo/seed`
   operation. Deployments do not seed data during startup.
2. Generate a deterministic, rolling 72-hour set for eight stations. Baseline readings use the
   established simulator's seasonal, diurnal, pressure-tide, humidity and correlated-noise model;
   deliberate fault scenarios are applied beside those baselines. Every generated station and
   observation carries a `simulated` flag; observations also carry the `skyguard_demo` source.
   The short-window drift fixture uses an intentionally accelerated 0.9 °C/day temperature ramp
   so sensor-health trend fields are visible in a demo; it is not the PRD's 0.1 °C/day validation
   scenario.
3. Pass new observations through the existing ingest service and Redis stream. The production
   worker remains responsible for creating verdicts, alerts, imputations and sensor-health data.
4. Treat the seed operation as idempotent for stored timestamps. Raw observations remain
   immutable, and subsequent runs reuse the established demo-window end rather than shifting
   fault scenarios or re-enqueueing stored observations.
5. Add provenance to station and sensor-health records so those UI/API surfaces can identify
   simulation-derived data without guessing from station names.
6. Do not generate or alter evaluation metrics to make demo dashboards appear populated.
7. Include nearby baseline peers for spatial demonstrations; the fault Lab and alert feed must show
   worker-derived results, not labels fabricated by the seeder.
