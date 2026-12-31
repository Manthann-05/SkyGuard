# SkyGuard Deployment Guide

SkyGuard supports three deployment topologies:

1. **Free Tier ($0/month): Vercel + Render Free + Neon Free Postgres + Upstash Free Redis** — zero credit card trial expiry, full L0–L5 embedded worker, HTTPS + WebSockets.
2. **Docker Compose** — local development or single-VPS deployment (full TimescaleDB hypertable).
3. **Separate API/Worker PaaS** — use `infra/Dockerfile.api` and `infra/Dockerfile.worker` if scaling beyond free tier.

## Current hosted deployment

- Web app: [https://sky-guard-iota.vercel.app/](https://sky-guard-iota.vercel.app/)
- API base URL: `https://skyguard-api-hnws.onrender.com/api/v1`
- API health: [https://skyguard-api-hnws.onrender.com/api/v1/healthz](https://skyguard-api-hnws.onrender.com/api/v1/healthz)
- Live feed: `wss://skyguard-api-hnws.onrender.com/api/v1/live`

---

## Option 1: $0/month Free Tier (Vercel + Render + Neon + Upstash)

> **Why embedded worker?** Render's free plan only gives a free `web` service (background workers are paid). Setting `EMBEDDED_WORKER=true` (default in `infra/Dockerfile.render`) runs the L0–L5 inference worker cleanly inside the FastAPI lifespan — zero extra cost.
>
> **Why Neon + Upstash?** Render's free Postgres expires after 30 days. **Neon Free** (0.5 GB Postgres, no expiry) and **Upstash Free** (500k Redis commands/month, TLS `rediss://`) stay free permanently. Alembic automatically uses standard indexed PostgreSQL when `timescaledb` isn't installed, and `WORKER_BLOCK_MS=15000` reduces idle Redis commands by 15× while keeping ingest-to-verdict latency instant when messages arrive.

### Step 1: Free Database (Neon)
1. Sign up at [neon.tech](https://neon.tech) → **New Project** (`skyguard`).
2. Copy the **Connection String** (`postgresql://...neon.tech/neondb?sslmode=require...`).
3. Both `skyguard-api` and `skyguard-worker` automatically normalize `postgres://` / `postgresql://`, convert `sslmode=require` → `ssl=require` for `asyncpg`, and strip `channel_binding`.

### Step 2: Free Redis (Upstash)
1. Sign up at [upstash.com](https://upstash.com) → **Create Database** (Redis, Regional, closest to your Render region).
2. Copy the `rediss://default:...` URL.

### Step 3: Free Backend (Render)
1. Sign up at [render.com](https://render.com) → **New → Blueprint** → connect `Manthann-05/SkyGuard`.
   - Render detects [render.yaml](../render.yaml) automatically (`plan: free`, `infra/Dockerfile.render`, health check `/api/v1/healthz`, auto-generated 32+ char `API_KEY_PEPPER` and `ADMIN_API_KEY`).
2. Fill in the 3 prompted env vars:
   - `DATABASE_URL` = your Neon connection string
   - `REDIS_URL` = your Upstash `rediss://...` URL
   - `CORS_ORIGINS` = `https://sky-guard-iota.vercel.app`
3. Wait for deploy to turn **Live**. The current Render URL is
   `https://skyguard-api-hnws.onrender.com`.
   - The blueprint enables the protected demo-seed operation; it does not seed data on startup.

> **Cold start note:** Render Free sleeps after 15 min idle (~30–50 s wake-up on the first visit). Free uptime monitoring hitting `GET /api/v1/healthz` every 14 min keeps it warm if needed (Render includes 750 free hours/month).

### Step 4: Free Frontend (Vercel)
1. Sign in at [vercel.com](https://vercel.com) → **Add New → Project → Import `Manthann-05/SkyGuard`**.
2. Set:
   - **Framework Preset:** Next.js
   - **Root Directory:** `apps/web`
   - **Install Command:** `pnpm install --frozen-lockfile`
   - **Build Command:** `cd ../.. && pnpm build:web`
3. Add **Environment Variables** *(baked at build time!)*:
   - `NEXT_PUBLIC_API_BASE_URL` = `https://skyguard-api-hnws.onrender.com/api/v1`
   - `NEXT_PUBLIC_WS_URL` = `wss://skyguard-api-hnws.onrender.com/api/v1/live`
4. Click **Deploy**. The current Vercel URL is `https://sky-guard-iota.vercel.app/`.

### Step 5: Connect CORS & Smoke-Test
1. On Render → `skyguard-api` → **Environment**:
   - Set `CORS_ORIGINS` = `https://sky-guard-iota.vercel.app`
   - Save (Render auto-redeploys).
2. Verify:
   - `GET https://skyguard-api-hnws.onrender.com/api/v1/healthz` → `{"status":"ok","database":"connected",...}`
   - `GET https://sky-guard-iota.vercel.app/console` → API connected, `Live socket connected`
   - `GET https://sky-guard-iota.vercel.app/lab` → ONNX model loads & shows inference time (`ms`)
   - Unauthenticated `POST /api/v1/stations` and `POST /api/v1/observations` → **`401`**

### Step 6: Seed the Simulated Demo Network

The seed operation creates eight clearly named simulated stations and up to 72 hours of hourly
T/P/RH observations. It routes the immutable observations through the normal ingest and Redis
worker pipeline; verdicts, alerts, health snapshots and imputations are produced by the worker.
It never changes existing raw readings or adds synthetic model-performance metrics. The operation
is idempotent: repeat requests reuse the stored demo-window timestamp and do not enqueue duplicates.

1. In Vercel, set `NEXT_PUBLIC_DEMO_MODE=true` and redeploy so every page displays the simulated
   data notice.
2. From a trusted operator terminal, read `ADMIN_API_KEY` from Render's Environment settings and
   call the protected endpoint:

```bash
curl -X POST https://skyguard-api-hnws.onrender.com/api/v1/demo/seed \
  -H "X-Admin-Key: $ADMIN_API_KEY"
```

3. Check `accepted_observation_count` and `queued_observation_count` in the response. The web UI
   can show observations immediately; verdicts, alerts and health rows appear as the worker
   processes the queue. Refresh the console after processing completes.
4. Repeat the request if needed; already stored timestamps are not re-enqueued.

For Docker Compose, set `ADMIN_API_KEY`, `DEMO_DATA_ENABLED=true`, and
`NEXT_PUBLIC_DEMO_MODE=true` in `.env`, bring the stack up, then call
`http://localhost:8000/api/v1/demo/seed` with the same `X-Admin-Key` header.

### Step 7: Register a Separate Demo Station & Provision Key
```bash
# Grab ADMIN_API_KEY from Render -> Environment
curl -X POST https://skyguard-api-hnws.onrender.com/api/v1/stations \
  -H "Content-Type: application/json" \
  -H "X-Admin-Key: $ADMIN_API_KEY" \
  -d '{"id":"IND-DEL-DEMO","name":"Delhi Demo (Simulated)","lat":28.5844,"lon":77.2058,"elevation_m":216,"cadence_s":3600,"pressure_type":"station","region":"plains"}'

# Run inside Render Shell (secret printed once)
skyguard-api provision-key --station-id IND-DEL-DEMO --name demo-sim
```

> **Model note:** `ml/artifacts/l3_autoencoder.json` is baked into `infra/Dockerfile.render`. `l5_fusion.json` and `eval_phase4_report.json` are gitignored, so the free deployment runs in safe `l0_l5_fallback` mode (full L0–L4 + L5 deterministic fusion) unless you supply those artifacts.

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

Never expose ports `5432` or `6379` directly to the public internet; terminate HTTPS with Caddy or Nginx.

## Production Checklist

1. Set `APP_ENV=production`, `API_KEY_PEPPER` (32+ chars), and `ADMIN_API_KEY` (32+ chars).
2. Replace default database credentials; keep secrets in your platform's secret store.
3. Restrict database and Redis access; terminate TLS publicly.
4. Set explicit `CORS_ORIGINS` and bake `NEXT_PUBLIC_*` URLs at frontend build time.
5. Schedule PostgreSQL backups.
6. Provision station-scoped ingest keys out-of-band; keep firmware `sdkconfig` private.
7. Keep `"Simulated"` badges visible until models are validated on real station observations.

## ESP32 Deployment

Build and flash firmware separately using ESP-IDF (`firmware/esp32/README.md`). Cloud deployment does not build or flash the device.
