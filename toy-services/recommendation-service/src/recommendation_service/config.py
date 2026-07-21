"""Configuration for recommendation-service.

Same pattern as the backend's core/config.py: one Settings class, read
once from the environment, no scattered os.environ.get() calls. Kept
self-contained (not imported from the backend package) since every toy
service is an independently deployable unit — see Phase 1, Section 2.
"""

from enum import StrEnum
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    CI = "ci"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"
    chaos_mode: bool = False

    service_name: str = "recommendation-service"
    port: int = 8004

    user_service_url: str = "http://localhost:8001"
    order_service_url: str = "http://localhost:8002"
    notification_service_url: str = "http://localhost:8003"
    recommendation_service_url: str = "http://localhost:8004"


@lru_cache
def get_settings() -> Settings:
    return Settings()
