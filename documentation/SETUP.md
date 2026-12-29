# Setup & Installation

## Prerequisites

- Python 3.12
- Node.js 22 and pnpm 10.33.4
- Docker Desktop for the local PostgreSQL/TimescaleDB, Redis, API, worker, and web stack
- ESP-IDF 5.4.x only when building or flashing the ESP32-S3 firmware

## 1. Install dependencies

From the repository root:

```powershell
uv sync
pnpm install --frozen-lockfile
```

The TFLite export test uses the optional TensorFlow export dependency in the ML project. Follow its
package extra instructions when TensorFlow is not installed.

## 2. Configure local environment

Copy `.env.example` to `.env`. Development values are provided for local services; use a random
`API_KEY_PEPPER` of at least 32 characters for production. See [ENVIRONMENT.md](ENVIRONMENT.md).

## 3. Start services

```powershell
docker compose -f infra/docker-compose.yml up --build -d
```

- Web: `http://localhost:3000`
- API: `http://localhost:8000`
- OpenAPI docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/api/v1/healthz`

Compose applies Alembic migrations from the API container and starts the Redis-backed worker.

## 4. Provision an ingest key

Register a station through `POST /api/v1/stations`, then provision an ingest key using the API CLI
and the configured database/pepper:

```powershell
uv run --package skyguard-api skyguard-api provision-key --station-id <station-id> --name <device-name>
```

The generated secret is shown once. Keep it private and configure it on the device as described in
[`../firmware/esp32/README.md`](../firmware/esp32/README.md).

## 5. Verify the workspace

```powershell
make check
uv run pytest
```

The default test suite uses repository tests and includes native edge-rule tests when `g++` is
available. To run focused export parity checks:

```powershell
uv run pytest -q ml/tests/test_tflite_export.py ml/tests/test_onnx_export.py
```

## Common issues

| Symptom                          | Likely cause                                          | Resolution                                      |
| -------------------------------- | ----------------------------------------------------- | ----------------------------------------------- |
| API cannot connect to PostgreSQL | Services are still starting or URL is incorrect       | Check Compose health and `DATABASE_URL`         |
| Worker has no observations       | API/Redis configuration mismatch or no ingest traffic | Check Redis stream name and API logs            |
| Ingest returns 401/403           | Missing, inactive, or station-mismatched key          | Provision an active key for that exact station  |
| Alembic fails on startup         | Database is not TimescaleDB-compatible                | Use PostgreSQL with TimescaleDB extension       |
| Firmware build command missing   | ESP-IDF environment is not installed/activated        | Install and activate ESP-IDF 5.4.x              |
| L3 stays not-ready on device     | Hourly window has not accumulated or has a long gap   | Allow 24 hourly observations; check RTC history |

The ESP32 model is simulated and the BME280 is demo-grade; see [KNOWN_ISSUES.md](KNOWN_ISSUES.md)
before deployment.
