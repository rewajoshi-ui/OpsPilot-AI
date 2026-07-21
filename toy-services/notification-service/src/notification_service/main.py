"""FastAPI entrypoint for notification-service."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .chaos import ChaosMiddleware, build_chaos_router, register_chaos_exception_handler
from .config import get_settings
from .errors import register_error_handlers
from .logging_config import configure_logging, get_logger
from .middleware import RequestIDMiddleware
from .notifications import router as notifications_router
from .notifications import worker_loop

log = get_logger(__name__)

health_router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str


@health_router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service="notification-service")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    worker_task = asyncio.create_task(worker_loop())
    log.info("delivery_worker_started")
    yield
    worker_task.cancel()
    log.info("delivery_worker_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(environment=settings.environment.value, log_level=settings.log_level)
    log.info("app_starting", service=settings.service_name, chaos_mode=settings.chaos_mode)

    app = FastAPI(
        title="OpsPilot toy service: notification-service",
        version="0.1.0",
        description="Fake email/SMS delivery via an in-process queue and worker.",
        lifespan=lifespan,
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
    app.include_router(notifications_router)

    return app


app = create_app()
