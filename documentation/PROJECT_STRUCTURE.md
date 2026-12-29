# Project Structure

```text
SkyGuard/
├── apps/
│   ├── api/                    # FastAPI REST/WebSocket API, SQLAlchemy models, Alembic migrations
│   ├── worker/                 # Redis consumer and L0-L5 inference pipeline
│   └── web/                    # Next.js console, landing, Fault Lab, and replay
├── packages/
│   └── contracts/              # OpenAPI JSON and generated TypeScript API types
├── ml/
│   ├── src/skyguard_ml/        # Data sources, simulator, injector, evaluation, exports
│   ├── tests/                  # ML export and firmware-core parity checks
│   └── artifacts/              # Tracked source model and generated evaluation artifacts
├── firmware/
│   └── esp32/                  # ESP-IDF project and native edge-rule tests
├── infra/                      # Dockerfiles and docker-compose.yml
├── docs/                       # PRD, model/data references, use cases, phase ADRs
├── documentation/              # Project guides and operational reference
├── scripts/                    # Contract export, gradient check, load-test launcher
├── pyproject.toml              # uv workspace, Ruff, mypy, and pytest configuration
├── uv.lock
├── package.json                # pnpm workspace scripts
└── pnpm-lock.yaml
```

## Main responsibilities

| Path                                        | Responsibility                                                   |
| ------------------------------------------- | ---------------------------------------------------------------- |
| `apps/api/src/skyguard_api/routers/`        | REST and WebSocket endpoint definitions                          |
| `apps/api/src/skyguard_api/services/`       | API service orchestration and security                           |
| `apps/api/src/skyguard_api/models/`         | SQLAlchemy persistence entities                                  |
| `apps/api/alembic/`                         | Database migrations                                              |
| `apps/worker/src/skyguard_worker/pipeline/` | L0-L5 detector layers and verdict construction                   |
| `apps/web/src/app/`                         | Next.js routes and page composition                              |
| `apps/web/src/components/`                  | Console, station, health, Fault Lab, landing, replay UI          |
| `ml/src/skyguard_ml/data/`                  | Source downloaders, station metadata, simulator, fault injection |
| `ml/src/skyguard_ml/eval/`                  | Reproducible baseline and full-pipeline evaluations              |
| `firmware/esp32/main/`                      | ESP32-S3 sensor, edge inference, queue, and app startup          |
| `docs/decisions/`                           | Accepted implementation decisions for phases 1–8                 |
| `documentation/`                            | Setup, architecture, API, data, and deployment guides            |
