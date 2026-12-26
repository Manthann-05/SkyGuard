from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+asyncpg://skyguard:change-me-local-only@localhost:5432/skyguard"
    redis_url: str = "redis://localhost:6379/0"
    redis_stream_obs: str = "skyguard:observations"
    cors_origins: str = "http://localhost:3000"
    api_key_pepper: str = "change-me-local-only"
    ask_station_enabled: bool = False
    model_version: str = "0.1.0-skeleton"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
