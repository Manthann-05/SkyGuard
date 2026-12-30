from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    ask_station_enabled: bool = False
    model_version: str = "2026.12.p4-l0l5"
    eval_report_path: str = "ml/artifacts/eval_phase4_report.json"

    @model_validator(mode="after")
    def normalize_and_validate(self) -> "Settings":
        if self.database_url.startswith("postgres://"):
            self.database_url = self.database_url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif self.database_url.startswith("postgresql://"):
            self.database_url = self.database_url.replace(
                "postgresql://", "postgresql+asyncpg://", 1
            )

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
