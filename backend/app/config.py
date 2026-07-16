from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_prefix="OPENLENS_", extra="ignore"
    )

    app_name: str = "OpenLens"
    environment: str = "development"
    database_url: str = "sqlite:///./openlens.db"
    cors_origins: str = "http://localhost:5173"
    user_agent: str = "OpenLens/0.3 (public-data research tool)"
    request_timeout: float = Field(default=15.0, ge=1, le=60)
    collector_concurrency: int = Field(default=4, ge=1, le=16)
    min_request_interval: float = Field(default=0.75, ge=0, le=10)
    scheduler_enabled: bool = False
    scheduler_poll_seconds: float = Field(default=30.0, ge=5, le=3600)

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
