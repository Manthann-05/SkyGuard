# Environment Variables & Configuration

Copy `.env.example` to `.env` for local Compose overrides. Keep `.env`, credentials, and device
`sdkconfig` files out of version control.

---

## API and storage

| Variable            | Description                             | Default / notes                                  |
| ------------------- | --------------------------------------- | ------------------------------------------------ |
| `APP_ENV`           | Runtime environment                     | `development`; use `production` for deployed API |
| `LOG_LEVEL`         | API logging level                       | `INFO`                                           |
| `DATABASE_URL`      | SQLAlchemy async PostgreSQL connection  | Local development default in `.env.example`      |
| `POSTGRES_USER`     | Compose database user                   | `skyguard`                                       |
| `POSTGRES_PASSWORD` | Compose database password               | Replace default before deployment                |
| `POSTGRES_DB`       | Compose database name                   | `skyguard`                                       |
| `REDIS_URL`         | Redis connection URL                    | `redis://localhost:6379/0` outside Compose       |
| `REDIS_STREAM_OBS`  | Observation stream name                 | `skyguard:observations`                          |
| `CORS_ORIGINS`      | Comma-separated allowed browser origins | `http://localhost:3000`                          |
| `ADMIN_API_KEY`     | Admin authentication secret             | Required to use protected admin operations       |
| `DEMO_DATA_ENABLED` | Enables the admin-only simulated seed   | `false`; explicitly enable for demo deployments  |

## Ingest security and optional station assistant

| Variable              | Description                                   | Default / notes                                                              |
| --------------------- | --------------------------------------------- | ---------------------------------------------------------------------------- |
| `API_KEY_PEPPER`      | Secret used for HMAC-SHA256 API-key hashing   | Placeholder only for development; production requires at least 32 characters |
| `ASK_STATION_ENABLED` | Enables optional LLM explanation feature      | `false`                                                                      |
| `LLM_API_KEY`         | Credential for the optional station assistant | Unset by default                                                             |

## Frontend

| Variable                   | Description                | Default                           |
| -------------------------- | -------------------------- | --------------------------------- |
| `NEXT_PUBLIC_API_BASE_URL` | Browser-visible API root   | `http://localhost:8000/api/v1`    |
| `NEXT_PUBLIC_WS_URL`       | Live verdict WebSocket URL | `ws://localhost:8000/api/v1/live` |
| `NEXT_PUBLIC_DEMO_MODE`    | Shows the simulated-data notice on every page | `false`; set `true` for demo deployments |

## Worker and model settings

The worker and API also support settings such as `REDIS_CHANNEL_VERDICTS`,
`MODEL_VERSION`, and `EVAL_REPORT_PATH`; defaults are defined in
`apps/api/src/skyguard_api/config.py` and the worker configuration module. Compose injects service
URLs for in-network connections.

## Firmware configuration

Wi-Fi, API URL, station ID, station key, elevation, I2C pins/address, hourly cadence, and tensor arena
size are configured through ESP-IDF `menuconfig`. They are stored in local `firmware/esp32/sdkconfig`
and must not be committed. HTTPS is required unless the explicit local-development HTTP option is
enabled.
