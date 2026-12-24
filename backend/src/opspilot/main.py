"""FastAPI application entrypoint.

Deliberately thin: construct settings, configure logging, wire up
middleware and error handling, mount routers, manage startup/shutdown.
Anything more belongs in a lower layer (services, repositories, agents).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from opspilot.agents.graph import graph_session
from opspilot.api.v1.router import api_router
from opspilot.core.config import get_settings
from opspilot.core.error_handlers import register_exception_handlers
from opspilot.core.logging import configure_logging, get_logger
from opspilot.core.middleware import RequestIDMiddleware
from opspilot.db.redis import close_redis, get_redis_client
from opspilot.db.session import get_engine

log = get_logger(__name__)

OPENAPI_TAGS = [
    {"name": "health", "description": "Liveness/readiness checks."},
    {
        "name": "authentication",
        "description": "Session-backed login, refresh, current user and logout.",
    },
    {"name": "organizations", "description": "Organization Management — the multi-tenancy root."},
    {"name": "users", "description": "User Management, scoped to an organization."},
    {"name": "projects", "description": "Project Management, scoped to an organization."},
    {"name": "services", "description": "Service Registry, scoped to a project."},
    {"name": "incidents", "description": "Authenticated incident review."},
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings)
    log.info(
        "app_starting",
        environment=settings.environment.value,
        chaos_mode=settings.chaos_mode,
    )

    # Touch each resource once at startup so a misconfigured environment
    # fails immediately and loudly, not on the first request that happens
    # to need it.
    get_engine()
    get_redis_client()
    async with graph_session(settings, setup=True):
        pass

    yield

    log.info("app_shutdown")
    await get_engine().dispose()
    await close_redis()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="OpsPilot AI",
        description="AI-powered incident response and root cause analysis platform.",
        version="0.1.0",
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )

    # Order matters: middleware added last runs first on the way in.
    # RequestIDMiddleware must run before anything that logs, so every log
    # line — including ones from later middleware — carries the request ID.
    app.add_middleware(RequestIDMiddleware)

    # Permissive CORS in local dev only. Non-local environments must set an
    # explicit allow-list — called out here so it can't be forgotten
    # silently when the app is first deployed anywhere real.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.environment.value == "local" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/incident-console", response_class=FileResponse, include_in_schema=False)
    async def incident_console() -> FileResponse:
        return FileResponse(Path(__file__).with_name("static") / "incident.html")

    return app


app = create_app()
