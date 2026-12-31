# SkyGuard

**A trust layer for Automatic Weather Stations (AWS).** SkyGuard evaluates temperature, station
pressure, and relative humidity observations to help distinguish real weather from sensor faults,
explain the evidence, and preserve the original readings.

The project is developed for SIH 2026 Problem Statement 26073 (MoES / IMD). It is a research and
demonstration system, not an operational meteorological service.

---

## Live deployment

- Web app: [SkyGuard on Vercel](https://sky-guard-iota.vercel.app/)
- API base URL: `https://skyguard-api-hnws.onrender.com/api/v1`
- API health: [Render health endpoint](https://skyguard-api-hnws.onrender.com/api/v1/healthz)

## What it does

- Ingests station observations through a FastAPI API and processes them with a six-layer detection
  pipeline (L0–L5).
- Stores raw observations separately from verdicts, alerts, sensor-health records, and imputations.
- Provides a Next.js console, station detail, health queue, live feed, replay, and interactive Fault
  Lab.
- Supports NOAA ISD and Open-Meteo data preparation, seeded simulation, fault injection, and
  reproducible evaluation.
- Includes ESP32-S3 firmware for BME280 sampling, edge checks, and authenticated store-and-forward
  ingestion.

## Important limitations

- Current L3 model training and calibration use simulated data; the model card reports evaluation
  results below the PRD event-F1 target. Do not rely on model verdicts for operational weather
  decisions.
- The ESP32 firmware has not yet been verified with a complete ESP-IDF device build and hardware
  run. Latency, energy, deep-sleep, and physical queue-recovery measurements are not established.
- BME280 is demo-grade hardware, not a meteorological-grade sensor.
- The load-test utility has local/mock test coverage, but no measured 500- or 5,000-station result
  is claimed.

See [Known Issues](documentation/KNOWN_ISSUES.md) and the
[Model Card](documentation/model-card.md) before deployment.

---

## Architecture

```text
ESP32 / simulator / CSV
          |
          v
   FastAPI ingest -------> PostgreSQL + TimescaleDB
          |                             ^
          v                             |
       Redis Streams ---> L0-L5 worker
                                  |
                                  v
                  REST + WebSocket + Redis Pub/Sub
                                  |
                                  v
                          Next.js web app
```

The web app, API, worker, database, and Redis run as separate services. See
[System Architecture](documentation/ARCHITECTURE.md) for data flow and component boundaries.

## Technology

| Area              | Stack                                                  |
| ----------------- | ------------------------------------------------------ |
| Web               | Next.js 15, React 19, TypeScript, Tailwind CSS         |
| Browser inference | ONNX Runtime Web                                       |
| API               | FastAPI, Pydantic, Uvicorn                             |
| Pipeline worker   | Python, Redis Streams                                  |
| Persistence       | PostgreSQL 16, TimescaleDB, SQLAlchemy, Alembic        |
| ML/data           | NumPy, pandas, scikit-learn, LightGBM, SHAP, ONNX      |
| Edge              | ESP-IDF 5.4.x, ESP32-S3, BME280, TensorFlow Lite Micro |

---

## Quick start

### Prerequisites

- Python 3.12
- Node.js 22 and pnpm 10.33.4
- Docker Desktop

### Install and run

From the repository root in PowerShell:

```powershell
uv sync
pnpm install --frozen-lockfile
Copy-Item .env.example .env
```

Review `.env`; replace development credentials before any shared or deployed use. Then start the
stack:

```powershell
docker compose -f infra/docker-compose.yml up --build -d
```

Local URLs:

| Service              | URL                                    |
| -------------------- | -------------------------------------- |
| Web app              | `http://localhost:3000`                |
| API                  | `http://localhost:8000`                |
| Interactive API docs | `http://localhost:8000/docs`           |
| API health           | `http://localhost:8000/api/v1/healthz` |

Compose starts TimescaleDB, Redis, the API, worker, and web application. The API container runs
Alembic migrations during startup.

### Provision a station ingest key

Register a station through `POST /api/v1/stations`, then provision a station-scoped key:

```powershell
uv run --package skyguard-api skyguard-api provision-key --station-id <station-id> --name <device-name>
```

The secret is displayed once. Store it securely and configure it on the device; do not commit it.
Production requires `API_KEY_PEPPER` to be a non-placeholder secret of at least 32 characters.

### Stop local services

```powershell
docker compose -f infra/docker-compose.yml down
```

---

## Development and validation

Run the repository checks:

```powershell
uv run ruff check apps/api apps/worker ml scripts
uv run mypy apps/api/src apps/worker/src ml/src
pnpm check:gradients
pnpm lint:web
pnpm typecheck:web
uv run pytest
```

The gradient check enforces the no-gradient UI requirement. Native edge-rule tests run when a
supported `g++` compiler is available. Model export parity tests require the optional TensorFlow
export dependency.

To run the simulated ingest load tool against local development services, create a private JSON
credential file containing registered test station IDs and keys, then use:

```powershell
uv run python scripts/load_test_ingest.py `
  --base-url http://127.0.0.1:8000/api/v1 `
  --credentials .\load-stations.json `
  --station-count 500 `
  --duration-seconds 60 `
  --measure-verdict-latency
```

Requests are explicitly marked simulated. Do not run this write test against production. The tool
reports observed results; repository documentation does not claim a scale target has passed until
the test is run against a provisioned deployment.

---

## Repository map

```text
apps/api/           FastAPI endpoints, database models, and migrations
apps/worker/        Redis consumer and L0-L5 pipeline
apps/web/           Console, station views, Fault Lab, and replay
packages/contracts/ OpenAPI contract and generated TypeScript API types
ml/                 Data sources, simulator, fault injection, evaluation, and model exports
firmware/esp32/     ESP-IDF ESP32-S3 firmware and native edge tests
infra/              Dockerfiles and Compose deployment
documentation/      PRD, model/data references, use cases, phase decisions, and project guides
```

---

## Documentation

| Guide                                                       | Purpose                                           |
| ----------------------------------------------------------- | ------------------------------------------------- |
| [Setup](documentation/SETUP.md)                             | Local installation and verification               |
| [API Endpoints](documentation/API_ENDPOINTS.md)             | HTTP and WebSocket routes                         |
| [Architecture](documentation/ARCHITECTURE.md)               | Component boundaries and data flow                |
| [Database](documentation/DATABASE.md)                       | Persistence schema and migrations                 |
| [Environment](documentation/ENVIRONMENT.md)                 | Runtime and firmware configuration                |
| [Deployment](documentation/DEPLOYMENT.md)                   | Compose and production checklist                  |
| [Features](documentation/FEATURES.md)                       | Current capabilities                              |
| [External APIs](documentation/EXTERNAL_APIS.md)             | Weather sources and integrations                  |
| [Design Decisions](documentation/DESIGN_DECISIONS.md)       | Accepted architectural choices                    |
| [Known Issues](documentation/KNOWN_ISSUES.md)               | Unverified areas and operational limits           |
| [Future Improvements](documentation/FUTURE_IMPROVEMENTS.md) | Candidate roadmap                                 |
| [Project Structure](documentation/PROJECT_STRUCTURE.md)     | Repository layout                                 |
| [Dependencies](documentation/DEPENDENCIES.md)               | Runtime and package requirements                  |
| [ESP32 Firmware](firmware/esp32/README.md)                  | Board setup, firmware build, and edge constraints |
| [Product Requirements](documentation/PRD.md)                | Product scope and acceptance targets              |
| [Data Sources](documentation/data-sources.md)               | Dataset provenance and simulated data boundaries  |
| [Model Card](documentation/model-card.md)                   | Evaluation results and model limitations          |
| [Use Cases](documentation/use-cases.md)                     | User journeys and product scenarios               |
| [Phase decisions](documentation/decisions/)                 | Accepted implementation decisions                 |

## License

No license is declared in this repository. Contact the maintainers before redistributing or
incorporating the project into another product.
