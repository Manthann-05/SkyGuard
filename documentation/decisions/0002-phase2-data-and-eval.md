# ADR 0002: Phase 2 Data Pipeline, Fault Taxonomy & Event-Level Evaluation

- **Status:** Accepted
- **Date:** 2026-12-27

## Context
Phase 2 establishes SkyGuard's reproducible data foundation, seeded fault injection, real-event false-alarm suite, and evaluation harness before building detection layers in Phases 3–4. We must avoid synthetic-only blind spots, prevent train/test leakage, and define exact matching rules for event-level metrics.

## Decisions
1. **Workspace packaging:** Add `ml` as a `uv` workspace member (`skyguard-ml`, `src/` layout) using only lightweight dependencies in Phase 2 (`numpy`, `pandas`, `httpx`). Heavy ML libraries (`lightgbm`, `scikit-learn`, `torch`, `onnxruntime`, `shap`) are deferred to Phases 3–4.
2. **Data provenance & pressure separation:**
   - Every observation DataFrame carries `source`, `pressure_type` (`station` | `sea_level`), and `simulated: bool`.
   - Helper `assert_consistent_pressure_type` rejects accidentally mixing `station` and `sea_level` pressure observations in a single series.
   - Offline reproducible runs of `make eval` use the seeded Indian AWS simulator and are explicitly tagged `"data_mode": "simulated"` in both JSON and Markdown reports. Real NOAA ISD (`sea_level` via `SLP`, `station` via `MA1`) and Open-Meteo (`station` via `surface_pressure`, marked `open_meteo_reanalysis`) downloaders are included for real historical ingestion.
3. **Fault subtype mapping:**
   - `spike`, `frozen`, `drift`, `step_bias`, `noise_burst` map directly to their verdict class.
   - Communication gaps (`NaN` / dropped rows) map to `comm_gap`.
   - Sentinels (`-999`), unit mix-ups (°F↔°C, Pa↔hPa), duplicate packets, and out-of-order packets map to `corrupt` (with packet-level anomalies recorded in a separate `packet_anomalies` ledger to mirror the `ingest_events` quarantine table).
4. **Event-level F1 matching rule:**
   - Ground-truth faults are tracked as `(station_id, fault_class, parameter, start_idx, end_idx)` events.
   - A ground-truth event is counted as a **true positive (TP)** if the detector flags at least one anomalous sample within `[start_idx, end_idx]` (strict overlap — no post-event grace window for the baseline).
   - **False positive (FP) events** are contiguous runs of predicted anomalous timestamps that do not overlap any ground-truth fault span.
   - **Detection delay** is measured in samples from `start_idx` to the first predicted anomalous sample inside the event (median and p95 reported).
   - **False alarms per station-week** is reported separately for (a) clean background observations and (b) the weather-event false-alarm suite (cyclones Biparjoy, Michaung, Remal, May 2024 heatwave, monsoon onset) so storm false alarms are never masked by aggregate F1.
5. **Leakage-free splits:**
   - 30 Indian reference stations across `coast` (8), `plains` (9), `desert` (6), and `hills` (7).
   - 6 stations held out for `test_spatial` (covering all 4 regimes); remaining 24 used for `train` and `test_temporal`.
   - Years 2021–2023 = train; year 2024 = future test (`test_temporal` and `test_spatial`).
6. **Calibration (ECE):**
   - Expected Calibration Error (ECE) uses 10 equal-width bins over binary anomaly confidence `[0, 1]`. Deterministic rule baselines report their fixed heuristic confidence explicitly so calibration error is never hidden.
