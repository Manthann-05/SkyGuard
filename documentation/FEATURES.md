# Key Features & Functionalities

## 1. Weather observation trust pipeline

- Ingest station temperature, pressure, and relative humidity with timestamp and pressure-type
  context.
- Apply an ordered L0-L5 pipeline for packet integrity, physics, temporal, multivariate, spatial,
  and final-verdict analysis.
- Keep original readings immutable and retain evidence/explanations with verdicts.

## 2. Fault handling and observability

- Detect or quarantine duplicate, out-of-order, gap, sentinel, and unit-mix-up packets.
- Evaluate physical range, dew-point sanity, rate-of-change, persistence, and humidity saturation
  rules.
- Produce verdict classes, per-layer evidence, severity, and sensor-health records.

## 3. Station console

- Live console, station detail, health queue, and live verdict feed.
- Replay views for exploring recorded pipeline output.
- UI routes include `/console`, `/stations/[stationId]`, `/health`, and `/replay`.

## 4. Fault Lab and model delivery

- Interactive browser Fault Lab runs the exported ONNX model.
- TFLite int8 export and numerical/decision parity checks support the ESP32-S3 edge path.
- The current L3 model and evaluation calibration are simulated, and must not be represented as
  operationally validated.

## 5. Edge store-and-forward

- ESP32-S3 firmware acquires BME280 readings, runs L0/L1/L3, and persists the original reading in a
  local queue before upload.
- Station-scoped API key authentication protects ingest.
- Queue records remain on device unless the server accepts them with HTTP 202.
- BME280 is demo-grade only; firmware build and hardware measurements remain separate acceptance
  checks.

## 6. Reproducible development

- Seeded simulator, fault injection, real-data downloader adapters, evaluation runners, generated
  OpenAPI/TypeScript contracts, and a simulated ingest load-test tool.
- No benchmark or production-capacity claim is made without a measured run.
- An admin-only, opt-in operation seeds a reproducible 72-hour simulated network through the
  production ingest and worker pipeline. Station, observation, verdict, alert and health
  provenance remains explicitly labeled; raw observations are not overwritten.
