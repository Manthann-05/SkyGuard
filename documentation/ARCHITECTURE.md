# System Architecture

## High-level overview

```text
ESP32 / simulator / CSV
          |
          v
    FastAPI ingest -------> PostgreSQL + TimescaleDB
          |                             ^
          v                             |
       Redis Streams ---> Inference worker (L0-L5)
                                      |
                                      +--> verdicts, alerts,
                                           health, imputations
          ^                             |
          |                             v
     REST + WebSocket <----------- Redis Pub/Sub
          |
          v
 Next.js web app (console, stations, health, Fault Lab, replay)
```

The monorepo separates the web client, API, worker, ML/evaluation package, shared TypeScript
contracts, and ESP32-S3 firmware. The architecture and current implementation are not identical in
every area; `KNOWN_ISSUES.md` records unverified components and limits.

## Observation path

1. A device, simulator, or data importer submits a timestamped observation to the API.
2. The API validates the payload and station-scoped ingest key, then writes/queues the record and
   publishes accepted observations to Redis Streams.
3. The worker consumes observations, applies the pipeline layers, and stores the verdict and
   related derived records in PostgreSQL/TimescaleDB.
4. The worker publishes live verdict updates through Redis Pub/Sub.
5. REST queries and the `/api/v1/live` WebSocket serve data to the Next.js application.

Raw observation values are immutable. Replacements or estimates belong in imputation records, not
in the observation row.

## Detection pipeline

| Layer | Responsibility                                                                      |
| ----- | ----------------------------------------------------------------------------------- |
| L0    | Validate packet integrity, timestamp order, duplicates, gaps, sentinels, and units  |
| L1    | Physics ranges, dew-point sanity, rates of change, and resolution-aware persistence |
| L2    | Temporal expected-value and residual checks                                         |
| L3    | Multivariate T/P/RH reconstruction and noise checks                                 |
| L4    | Compare station residuals with nearby stations                                      |
| L5    | Combine evidence into a class, confidence, severity, and explanation                |

The ESP32 path runs L0/L1 and the quantized L3 model. Browser Fault Lab inference uses ONNX. The
current L3 training/calibration data is simulated; do not treat these outputs as operationally
validated weather decisions.

## Web application

Next.js provides the public landing page and the console, station detail, sensor-health, Fault Lab,
and replay experiences. The shared `@skyguard/contracts` package is generated from the FastAPI
OpenAPI document. The Fault Lab runs browser inference using ONNX Runtime Web.

## Persistence and messaging

- **PostgreSQL + TimescaleDB:** station metadata, immutable observations, verdicts, alerts, sensor
  health, imputation values, ingest quarantine, API keys, and audit/feedback records.
- **Redis:** observation stream and live-verdict Pub/Sub; local Compose configuration also supplies
  the worker/API connection.
- **ESP32 SPIFFS:** store-and-forward queue for device readings; records are removed after the API
  acknowledges them with HTTP 202.

## Security boundaries

- Station ingest keys are station-scoped; the API stores HMAC-SHA256 hashes rather than raw keys.
- Production API configuration rejects the placeholder or a too-short `API_KEY_PEPPER`.
- Firmware requires HTTPS by default; local-development HTTP is an explicit opt-in.
- Do not commit credentials, `sdkconfig`, or load-test credential files.

See [API_ENDPOINTS.md](API_ENDPOINTS.md), [DATABASE.md](DATABASE.md), and
[DESIGN_DECISIONS.md](DESIGN_DECISIONS.md) for component contracts and decisions.
