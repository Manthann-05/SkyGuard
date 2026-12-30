# SkyGuard Deployment Guide

SkyGuard supports two deployment topologies:

1. **Vercel (`apps/web`) + Railway (`api`, `worker`, `timescaledb`, `redis`)** — recommended managed public demo setup (zero VPS maintenance, always-on worker, native HTTPS + WebSockets).
2. **Docker Compose** — local development or single-VPS deployment.

---

## Option 1: Vercel + Railway (Recommended Public Setup)

### A. Backend on Railway

Create **one Railway project** with four services:

1. **TimescaleDB (PostgreSQL 16)** — add a PostgreSQL database with the `timescaledb` extension enabled (e.g., Timescale Cloud free tier or Railway TimescaleDB template). Copy its connection string as `DATABASE_URL`. Both `skyguard-api` and `skyguard-worker` automatically normalize `postgres://` and `postgresql://` URLs to `postgresql+asyncpg://` (and Alembic uses `+psycopg2`).
2. **Redis** — add Railway's managed Redis service and note `REDIS_URL`.
3. **API service (`skyguard-api`)** — deploy from GitHub repo root using Dockerfile path `infra/Dockerfile.api`:
   - `APP_ENV=production`
   - `DATABASE_URL=<from Postgres>`
   - `REDIS_URL=<from Redis>`
   - `API_KEY_PEPPER=<random 32+ char hex>` (`openssl rand -hex 32`)
   - `ADMIN_API_KEY=<random 32+ char hex>` (protects `POST /api/v1/stations` via `X-Admin-Key`)
   - `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app`
   - *(Optional, for Vercel preview branches)* `CORS_ORIGIN_REGEX=^https://skyguard-.*\.vercel\.app$`
   - Health check path: `/api/v1/healthz`
   - Railway injects `PORT`; `Dockerfile.api` binds `--port ${PORT:-8000}` automatically.
   - Generate a public domain on Railway (e.g., `skyguard-api.up.railway.app`).
4. **Worker service (`skyguard-worker`)** — deploy from GitHub repo root using Dockerfile path `infra/Dockerfile.worker` (no public domain needed):
   - `DATABASE_URL=<from Postgres>`
   - `REDIS_URL=<from Redis>`
   - `ml/artifacts/l3_autoencoder.json` is baked into the worker image. To activate full L5 LightGBM fusion instead of `l0_l5_fallback`, run `uv run --package skyguard-ml python -m skyguard_ml.eval.phase4_runner` and attach or mount `l5_fusion.json` and `eval_phase4_report.json`.

### B. Frontend on Vercel

1. Import the GitHub repository (`Manthann-05/SkyGuard`) into Vercel.
2. Set **Root Directory** to `apps/web` (Vercel auto-detects `apps/web/vercel.json`, which configures immutable cache headers and `application/wasm` for `/onnxruntime/*`).
3. Set **Build Command** to `cd ../.. && pnpm build:web` and **Install Command** to `pnpm install --frozen-lockfile`.
4. Add **Environment Variables** (these are baked into the bundle at build time):
   - `NEXT_PUBLIC_API_BASE_URL=https://<your-railway-api>.up.railway.app/api/v1`
   - `NEXT_PUBLIC_WS_URL=wss://<your-railway-api>.up.railway.app/api/v1/live`
5. Deploy, then copy the resulting Vercel URL into `CORS_ORIGINS` on the Railway API service and redeploy the API.

### C. Register a Demo Station & Provision an Ingest Key

```bash
# 1. Register station (requires X-Admin-Key in production)
curl -X POST https://<your-railway-api>.up.railway.app/api/v1/stations \
  -H "Content-Type: application/json" \
  -H "X-Admin-Key: $ADMIN_API_KEY" \
  -d '{"id":"IND-DEL-DEMO","name":"Delhi Demo (Simulated)","lat":28.5844,"lon":77.2058,"elevation_m":216,"cadence_s":3600,"pressure_type":"station","region":"plains"}'

# 2. Provision station-scoped ingest key via Railway shell / CLI (secret printed once)
skyguard-api provision-key --station-id IND-DEL-DEMO --name demo-sim
```

### D. Post-Deploy Verification

- `GET https://<vercel-domain>/` -> `200` (landing globe & parallax)
- `GET https://<vercel-domain>/console` -> API `ok / connected`, `Live socket connected` (`wss://`)
- `GET https://<vercel-domain>/lab` -> loads `l3_autoencoder.onnx` + WASM, shows inference time (`ms`)
- Unauthenticated `POST https://<railway-api>/api/v1/observations` -> `401`
- Unauthenticated `POST https://<railway-api>/api/v1/stations` -> `401`

---

## Option 2: Docker Compose (Local / Single VPS)

From the repository root, copy `.env.example` to `.env`, set deployment-specific values, then run:

```powershell
docker compose -f infra/docker-compose.yml up --build -d
```

| Service       | Purpose                                        | Local port |
| ------------- | ---------------------------------------------- | ---------- |
| `timescaledb` | PostgreSQL 16 / TimescaleDB persistence        | 5432       |
| `redis`       | Observation streams and live verdict messaging | 6379       |
| `api`         | Alembic migrations and FastAPI service         | 8000       |
| `worker`      | L0-L5 processing                               | —          |
| `web`         | Next.js application                            | 3000       |

The API container applies Alembic migrations on startup. Never expose ports `5432` or `6379` directly to the public internet; terminate HTTPS with Caddy or Nginx in front of `api` and `web`.

## Production Checklist

1. Set `APP_ENV=production`, `API_KEY_PEPPER` (32+ chars), and `ADMIN_API_KEY` (32+ chars).
2. Replace default database credentials; keep secrets in your platform's secret store.
3. Restrict database and Redis access to private networking; terminate TLS publicly.
4. Set explicit `CORS_ORIGINS` and bake `NEXT_PUBLIC_*` URLs at frontend build time.
5. Schedule PostgreSQL backups and plan TimescaleDB retention policies.
6. Provision station-scoped ingest keys out-of-band; keep firmware `sdkconfig` private.
7. Keep `"Simulated"` badges visible until models are validated on real station observations.

## ESP32 Deployment

Build and flash firmware separately using ESP-IDF (`firmware/esp32/README.md`). Cloud deployment does not build or flash the device.
