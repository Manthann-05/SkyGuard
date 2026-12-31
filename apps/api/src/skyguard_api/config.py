from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_async_database_url(url: str) -> str:
    """Normalize postgres:// or postgresql:// URLs (incl. Neon sslmode) for asyncpg."""
    normalized = url
    if normalized.startswith("postgres://"):
        normalized = normalized.replace("postgres://", "postgresql+asyncpg://", 1)
    elif normalized.startswith("postgresql://"):
        normalized = normalized.replace("postgresql://", "postgresql+asyncpg://", 1)

    if normalized.startswith("postgresql+asyncpg://") and "?" in normalized:
        parts = urlsplit(normalized)
        params = []
        for k, v in parse_qsl(parts.query, keep_blank_values=True):
            if k == "channel_binding":
                continue
            if k == "sslmode":
                ssl_val = "require" if v in {"require", "verify-ca", "verify-full"} else v
                params.append(("ssl", ssl_val))
            else:
                params.append((k, v))
        normalized = urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment)
        )
    return normalized


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+asyncpg://skyguard:change-me-local-only@localhost:5432/skyguard"
    redis_url: str = "redis://localhost:6379/0"
    redis_stream_obs: str = "skyguard:observations"
    redis_channel_verdicts: str = "skyguard:live_verdicts"
    cors_origins: str = "http://localhost:3000"
    cors_origin_regex: str | None = None
    api_key_pepper: str = "change-me-local-only"
    admin_api_key: str | None = None
    demo_data_enabled: bool = False
    ask_station_enabled: bool = False
    embedded_worker: bool = False
    model_version: str = "2026.12.p4-l0l5"
    eval_report_path: str = "ml/artifacts/eval_phase4_report.json"

    @model_validator(mode="after")
    def normalize_and_validate(self) -> "Settings":
        self.database_url = normalize_async_database_url(self.database_url)

        if self.app_env.lower() in {"prod", "production"}:
            if self.api_key_pepper == "change-me-local-only" or len(self.api_key_pepper) < 32:
                raise ValueError(
                    "Production requires API_KEY_PEPPER with at least 32 characters."
                )
            if not self.admin_api_key or len(self.admin_api_key) < 32:
                raise ValueError(
                    "Production requires ADMIN_API_KEY with at least 32 characters."
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
