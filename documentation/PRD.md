# SkyGuard: PRD for Antigravity

Manthan Kadu · SIH 2026 problem statement 26073 (MoES / IMD) · Draft of 26 December 2026

## 0. Instructions to the building agent

- Read this whole file before writing code. Produce an implementation plan and wait for approval.
- Build one phase at a time (section 12). A phase is done only when its acceptance checks pass.
- Never invent metrics, data or API responses. Anything simulated is labelled “Simulated” in the UI.
- **No gradients anywhere in the UI, and above all none on buttons.**
- Where this PRD is silent, choose the simpler option and record it in `documentation/decisions/`.

## 1. Product

**SkyGuard is a trust layer for Automatic Weather Stations (AWS).** It takes temperature (T), station pressure (P) and relative humidity (RH), and answers four questions in real time: Is this reading believable? If not, what broke? How sure are we? What should replace it, and who should go and fix the sensor?

**SIH 2026 Problem Statement Details**
- **ID:** 26073
- **Title:** AI/ML-Based Intelligent Anomaly Detection for Automatic Weather Stations (AWS)
- **Organization:** Ministry of Earth Sciences (MoES) / India Meteorological Department (IMD)
- **Category:** Software
- **Theme:** Smart Education
- **Grand Challenge:** Build a self-aware and self-healing weather observation network capable of delivering trustworthy atmospheric data under all environmental conditions.

**The story that anchors the product.** On 29 May 2024 the Mungeshpur AWS in Delhi reported 52.9 °C. Other Delhi observations that day ranged from 45.2 to 49.1 °C, and IMD later found a sensor error of about 3 °C. The hard part: the heatwave was real *and* the sensor was wrong. SkyGuard must handle both at once.

**Users**

| User | Needs | Main screen |
| --- | --- | --- |
| Duty forecaster | Know whether an extreme value is real, in seconds | Console |
| Maintenance engineer | Ranked list of sensors to service | Health queue |
| Data scientist | Scores, evidence, labels, exports | Station detail, API |
| Judge or visitor | Understand it in 60 seconds | Landing page, Fault Lab |

**Assumption to state in the submission:** the only measured inputs are T, P and RH. Station latitude, longitude, elevation and the timestamp are used as context.

**Out of scope:** weather forecasting as a product, wind or rainfall inputs, automatic overwriting of raw data, native mobile apps.

## 2. Research summary

- **The common approach is already crowded.** Several public repos for 26073 combine range rules, Isolation Forest and a dashboard. Some go further with physics-first residuals and conformal p-values. So “we used ML” will not stand out.
- **Where to win:** a published, reproducible benchmark; proof that real storms are not flagged as faults; the same model core (L0, L1, L3) running on server, browser and ESP32; an interface where a judge can break a sensor and watch it get caught.
- **Data:** NOAA ISD has open hourly and synoptic station observations (temperature, dew point, pressure). Open-Meteo historical gives hourly data from 1940 for any point, but it is modelled reanalysis, much smoother than a real sensor. Use it for climatology and backfill, never as the only accuracy test.
- **IMD AWS feeds:** do not depend on one. Build an adapter so a real feed can be plugged in if a mentor provides it.

## 3. Success targets

These are targets to measure, not results to claim.

| Area (SIH weight) | Target | How it is proved |
| --- | --- | --- |
| Innovation (25%) | Event-versus-fault logic, in-browser model, Fault Lab | Live demo |
| Accuracy (20%) | Event-level F1 >= 0.85 on injected faults; spikes and frozen >= 0.95 | `make eval` report |
| Real time (15%) | p95 ingest to alert under 2 s at 500 stations | Load test |
| Explainability (10%) | Every alert has a rule or model evidence and one plain sentence | API contract test |
| Scalability (10%) | 5,000 simulated stations at 1 reading per minute | Load test |
| Deployability (10%) | One command: `docker compose up` | Fresh-machine run |
| UI (5%) | Lighthouse accessibility >= 95 | CI |
| Energy (5%) | Edge model <= 100 KB, inference <= 50 ms, deep sleep between samples | Measured on ESP32 |

Also target at most 1 false alarm per station per week, and drift of 0.1 °C per day detected within 14 days.

## 4. AI/ML design: a six-layer cascade

Cheap, certain checks run first. Learned models handle what physics cannot.

| Layer | Does | Method | Catches |
| --- | --- | --- | --- |
| L0 Ingest | Schema, order, duplicates, gaps, sentinel values | Deterministic | Communication and corruption errors |
| L1 Physics | Gross range, rate of change, persistence, dew point sanity | Rules, per-station config | Spikes, frozen values, impossible values |
| L2 Temporal | Predict each value; score the residual | Harmonic baseline (annual, 24 h, 12 h) plus LightGBM on lags | Out-of-pattern values |
| L3 Multivariate | Are T, P and RH behaving together? | Small 1D convolutional autoencoder on a 24 h window | Broken relationships, noise |
| L4 Spatial | Do neighbours agree? | Distance and elevation aware robust z-score on anomalies from each station's own normal | Local faults, bias |
| L5 Verdict | Fuse scores into class, confidence, severity | LightGBM classifier, isotonic calibration, conformal threshold | Final decision |

**Verdict classes:** `normal`, `weather_event`, `spike`, `frozen`, `drift`, `step_bias`, `noise_burst`, `comm_gap`, `corrupt`, `uncertain`.

**Domain rules**
- Dew point from T and RH (guard `0 < RH <= 100` before `ln`): `gamma = ln(RH/100) + 17.625*T/(243.04+T)`, then `Td = 243.04*gamma/(17.625-gamma)`.
- Tropical pressure has a regular twice-daily tide. The 12 h harmonic must model it, or it will be flagged.
- RH stuck near 100% during monsoon saturation is not automatically a frozen sensor. Check whether T and P are still moving.
- Persistence limits depend on sensor resolution. Infer them from each station's history.
- A change shared coherently by neighbours points to weather. A change in one station alone points to a fault.
- Neighbours can all be offline. Then lower confidence and allow `uncertain`; never force a verdict.

**Severity** = how far outside the expected interval x how long x how many channels. Levels: `info`, `warning`, `critical`. Store both numeric `severity_score` and `severity_level`. Severity and confidence are separate numbers.

**Explainability:** TreeSHAP on L5, per-channel reconstruction error from L3, and the L1 rule that fired. A template turns these into one plain sentence.

**Sensor health:** per sensor, a 0 to 100 score from recent fault rate, residual bias and noise. CUSUM on the neighbour-adjusted residual detects drift.

**Imputation:** blend temporal prediction and neighbour estimate weighted by uncertainty. Return value, 90% interval and method. Raw data is immutable.

## 5. Data and evaluation

1. Pull 3 or more years for 25 to 40 Indian stations across coast, plains, desert and hills.
2. Compute RH from dew point where RH is missing. Never mix station pressure with sea-level pressure; record `pressure_type` per observation.
3. Fit baselines only on training years. Test on a later year **and** on held-out stations.
4. Inject faults with a seeded generator: spike, frozen, drift, step_bias (+3 °C case), noise_burst, communication (gaps -> `comm_gap`; duplicates/out-of-order/-999/unit mix-ups -> `corrupt` or quarantine).
5. False-alarm suite: cyclones Biparjoy (Jun 2023), Michaung (Dec 2023), Remal (May 2024), May 2024 heatwave, monsoon onsets.
6. Report precision, recall, event-level F1, detection delay, false alarms per station-week, per-class confusion and calibration error.
7. Compare against threshold-only and Isolation Forest baselines, with layer ablations.

## 6. Experience and visual design

**Concept: the living synoptic chart.** Color tokens (always paired with label/symbol):

| Token | Hex | Use |
| --- | --- | --- |
| `chart` | `#E9EEF0` | Page background, light |
| `ink` | `#0E2233` | Text, borders; background in night-shift mode |
| `isobar` | `#1F5AA6` | Data lines, primary button |
| `warm-front` | `#C8372D` | Sensor fault |
| `occluded` | `#6B3FA0` | Genuine weather event |
| `clear` | `#1E7F63` | Healthy |

**Type:** `Archivo` variable (width axis) for display, `IBM Plex Sans` for UI and tabular numbers.

**Buttons:** solid fill, 2 px `ink` border, 6 px radius, 3 px solid offset shadow that collapses on press. No gradient, glow or glass blur. Visible focus ring. Minimum 44 px touch target. CI fails if `linear-gradient`, `radial-gradient`, `conic-gradient` or `bg-gradient` appears in UI source.

**Motion & Creative Direction:** High-craft editorial cartography inspired by Awwwards/Framer/Webflow showcases — kinetic variable-width typography, non-hijacked scroll-linked parallax, differential scroll speed layers, isobar SVG motion, and R3F 3D chapters (in Phase 7) — while strictly obeying zero gradients, zero glass blur, and `prefers-reduced-motion`.

## 7. Screens

`/`, `/console`, `/stations/[id]`, `/health`, `/lab`, `/replay`, `/docs`.

## 8. Architecture

`ESP32 / simulator / CSV -> Ingest (FastAPI) -> Redis Streams -> Inference worker (L0-L5, ONNX) -> PostgreSQL + TimescaleDB -> REST + WebSocket -> Next.js web app`.

## 9. Backend contract

Tables: `stations`, `observations` (hypertable), `ingest_events` (quarantine for duplicates/out-of-order/corrupt raw packets), `verdicts` (includes `explanation`, `parameters`, `severity_score`, `severity_level`, `simulated`), `imputations`, `alerts`, `sensor_health`, `feedback`, `users`, `api_keys`, `audit_log`.

Endpoints under `/api/v1`: `POST /observations`, `GET /stations`, `GET /stations/{id}`, `GET /stations/{id}/series`, `GET /alerts`, `PATCH /alerts/{id}`, `POST /alerts/{id}/feedback`, `GET /health/sensors`, `POST /lab/score`, `GET /models/current`, `WS /live`, `GET /healthz`, `GET /metrics`.

## 10. Edge (ESP32)

BME280 is demo-grade only (not meteorological grade). On device: L0, L1, and int8-quantised L3 (TFLite Micro). 3-way parity (Python / browser / ESP32) applies to `L0 + L1 + L3`.

## 11. Engineering standards

TypeScript strict (no `any`), Python fully typed, ESLint/Prettier/Ruff/mypy in CI, layered backend (`router -> service -> repository`), OpenAPI-generated TS types, structured JSON logs with request IDs, UTC storage / IST display, >= 80% coverage on pipeline code, WCAG 2.2 AA.

## 12. Build phases

1. Skeleton (`docker compose up`, gradient check, CI, schema, tokens, Button)
2. Data and truth (downloaders, simulator, fault injector, eval harness)
3. Core detection (L0, L1, L2, ingest, verdicts, live socket)
4. Intelligence (L3, L4, L5, SHAP, health, imputation)
5. Console (console, station, health screens)
6. Fault Lab (ONNX export, browser inference)
7. The show (3D landing, scroll parallax choreography, replays, fallbacks)
8. Edge and ship (firmware, parity, load test, docs)
