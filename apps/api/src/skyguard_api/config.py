from functools import lru_cache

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
    api_key_pepper: str = "change-me-local-only"
    ask_station_enabled: bool = False
    model_version: str = "2026.12.p4-l0l5"
    eval_report_path: str = "ml/artifacts/eval_phase4_report.json"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
