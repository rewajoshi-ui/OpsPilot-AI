"""FastAPI entrypoint for user-service."""

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .chaos import ChaosMiddleware, build_chaos_router, register_chaos_exception_handler
from .config import get_settings
from .errors import register_error_handlers
from .logging_config import configure_logging, get_logger
from .middleware import RequestIDMiddleware
from .users import router as users_router

log = get_logger(__name__)

health_router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str


@health_router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service="user-service")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(environment=settings.environment.value, log_level=settings.log_level)
    log.info("app_starting", service=settings.service_name, chaos_mode=settings.chaos_mode)

    app = FastAPI(
        title="OpsPilot toy service: user-service",
        version="0.1.0",
        description="User profile lookup, account status, and preferences.",
    )

    app.add_middleware(ChaosMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
    )

    register_error_handlers(app)
    register_chaos_exception_handler(app)

    app.include_router(health_router)
    app.include_router(build_chaos_router(settings))
    app.include_router(users_router)

    return app


app = create_app()
