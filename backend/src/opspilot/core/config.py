"""Centralized application configuration.

Every environment-derived value the backend needs lives here, and nowhere
else. Reading `os.environ.get(...)` scattered through the codebase is
explicitly avoided: it makes required-vs-optional config invisible, and
makes it impossible to fail fast at startup if something required is
missing. `Settings` below is the single source of truth, validated once
at process start.

This mirrors the `.env.example` at the repo root — every field here should
have a corresponding documented entry there.
"""

from enum import StrEnum
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    CI = "ci"
    STAGING = "staging"
    PRODUCTION = "production"


class LLMProvider(StrEnum):
    LOCAL = "local"
    HOSTED_FREE_TIER = "hosted_free_tier"


class CheckpointBackend(StrEnum):
    MEMORY = "memory"
    POSTGRES = "postgres"


class Settings(BaseSettings):
    """Application settings, populated from environment variables / .env.

    Field names intentionally match the .env.example keys exactly
    (case-insensitive) so there is exactly one place to look up what a
    given environment variable does.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"
    chaos_mode: bool = False

    # --- Backend API ---
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    jwt_secret_key: str = Field(..., description="Required — no insecure default.")
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7

    # --- Database ---
    database_url: str = Field(..., description="Async SQLAlchemy connection string.")

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"

    # --- Checkpointing (Phase 4) ---
    checkpoint_backend: CheckpointBackend = CheckpointBackend.MEMORY

    # --- LLM ---
    llm_provider: LLMProvider = LLMProvider.LOCAL
    ollama_base_url: str = "http://localhost:11434"
    hosted_llm_api_key: str = ""
    hosted_llm_model: str = ""

    # --- Observability ---
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    prometheus_url: str = "http://localhost:9090"
    loki_url: str = "http://localhost:3100"

    # --- Toy microservices ---
    user_service_url: str = "http://localhost:8001"
    order_service_url: str = "http://localhost:8002"
    notification_service_url: str = "http://localhost:8003"
    recommendation_service_url: str = "http://localhost:8004"

    @property
    def is_production(self) -> bool:
        return self.environment == Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide Settings singleton.

    Cached deliberately: Settings is read from the environment once per
    process, not re-parsed on every request. FastAPI routes depend on this
    via `Depends(get_settings)` so tests can override it cleanly.
    """
    return Settings()  # type: ignore[call-arg]  # required fields come from env/.env
