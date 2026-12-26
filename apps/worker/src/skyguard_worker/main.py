import asyncio
import json
import logging
import sys
from datetime import UTC, datetime

from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio import Redis

from skyguard_worker.pipeline import PIPELINE_LAYERS


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    redis_url: str = "redis://localhost:6379/0"
    redis_stream_obs: str = "skyguard:observations"
    poll_interval_s: float = 5.0


def _log(level: str, message: str) -> None:
    payload = {
        "ts": datetime.now(UTC).isoformat(),
        "level": level,
        "logger": "skyguard_worker",
        "message": message,
    }
    print(json.dumps(payload), file=sys.stdout, flush=True)


async def run_worker() -> None:
    settings = WorkerSettings()
    _log(
        "INFO",
        f"SkyGuard worker skeleton started layers={','.join(PIPELINE_LAYERS)} "
        f"stream={settings.redis_stream_obs}",
    )
    client: Redis | None = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        while True:
            try:
                assert client is not None
                await client.ping()
            except Exception as exc:
                _log("WARNING", f"Redis ping failed: {exc}")
            await asyncio.sleep(settings.poll_interval_s)
    finally:
        if client is not None:
            await client.aclose()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
