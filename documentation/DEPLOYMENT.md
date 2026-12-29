# Deployment Instructions

## Docker Compose

From the repository root, copy `.env.example` to `.env`, set deployment-specific values, then run:

```powershell
docker compose -f infra/docker-compose.yml up --build -d
```

Compose starts:

| Service       | Purpose                                        | Local port |
| ------------- | ---------------------------------------------- | ---------- |
| `timescaledb` | PostgreSQL 16 / TimescaleDB persistence        | 5432       |
| `redis`       | Observation streams and live verdict messaging | 6379       |
| `api`         | Alembic migrations and FastAPI service         | 8000       |
| `worker`      | L0-L5 processing                               | —          |
| `web`         | Next.js application                            | 3000       |

The API container applies Alembic migrations on startup. Compose includes development defaults and
does not configure an HTTPS reverse proxy. Do not expose it as a production deployment without
replacing defaults and adding network/TLS controls.

## Production checklist

1. Set `APP_ENV=production` and a randomly generated `API_KEY_PEPPER` of at least 32 characters.
2. Replace default database credentials; keep secrets in a managed secret store or protected
   environment, never in the image or repository.
3. Restrict database, Redis, API, and worker network access. Terminate TLS for public traffic.
4. Configure explicit `CORS_ORIGINS` and frontend API/WebSocket URLs for the deployment domain.
5. Back up PostgreSQL and plan TimescaleDB retention/capacity for the observation rate.
6. Provision station-scoped ingest keys out-of-band; keep firmware `sdkconfig` private.
7. Verify worker health, API health, ingest authentication, migration state, and alert processing.
8. Use operational weather decisions only after model evaluation against appropriate real station
   data. Current model evaluation and edge model calibration are simulated.

## ESP32 deployment

Build and flash the firmware separately using ESP-IDF. The firmware README covers board wiring,
station registration, key provisioning, HTTPS, store-and-forward, and remaining hardware
acceptance checks. API/worker Compose deployment alone does not build or flash the device.
