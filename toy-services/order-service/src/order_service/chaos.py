"""Fault injection — Phase 1, Section 2.2.

Local-development only. A tiny in-memory "active fault" that a
`ChaosMiddleware` checks on every request to a business route, and that
`POST /__chaos/inject` sets. This is what a future AI agent will use to
generate realistic incidents to investigate — see the module docstring
in each service's business logic file for what each fault looks like
from the outside.

Deliberately process-local, in-memory state: a toy service restarting
(or running as multiple replicas) losing its injected fault is fine for
local development and is not a concern this milestone needs to solve.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from enum import StrEnum

from fastapi import APIRouter, FastAPI, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from .config import Settings
from .errors import ErrorDetail, ErrorResponse
from .logging_config import get_logger

log = get_logger(__name__)

# Paths the chaos middleware never touches — health checks must stay
# reliable (Docker's HEALTHCHECK depends on it), and the chaos endpoint
# itself must always be reachable to turn a fault back off.
_EXEMPT_PATH_PREFIXES = ("/health", "/__chaos", "/docs", "/openapi.json", "/redoc")


class FaultType(StrEnum):
    LATENCY = "latency"
    HTTP_500 = "http_500"
    TIMEOUT = "timeout"
    RANDOM_FAILURE = "random_failure"


class ChaosInjectRequest(BaseModel):
    fault_type: FaultType
    duration_seconds: int = Field(
        default=60, ge=1, le=3600, description="How long the fault stays active"
    )
    latency_ms: int = Field(
        default=2000, ge=0, description="Extra delay added per request (latency fault)"
    )
    timeout_seconds: int = Field(
        default=30, ge=1, description="How long to hang before responding (timeout fault)"
    )
    probability: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Per-request failure chance (random_failure fault)"
    )


class ChaosStatus(BaseModel):
    active: bool
    fault_type: FaultType | None = None
    expires_in_seconds: float | None = None


class _ActiveFault:
    """The one fault currently in effect, if any. A single slot — a
    second `/__chaos/inject` call simply replaces whatever was active,
    which is the expected way to change or extend an ongoing experiment.
    """

    def __init__(self) -> None:
        self._request: ChaosInjectRequest | None = None
        self._expires_at: float | None = None

    def set(self, request: ChaosInjectRequest) -> None:
        self._request = request
        self._expires_at = time.monotonic() + request.duration_seconds

    def clear(self) -> None:
        self._request = None
        self._expires_at = None

    def current(self) -> ChaosInjectRequest | None:
        if self._request is None or self._expires_at is None:
            return None
        if time.monotonic() >= self._expires_at:
            self.clear()
            return None
        return self._request

    def status(self) -> ChaosStatus:
        fault = self.current()
        if fault is None or self._expires_at is None:
            return ChaosStatus(active=False)
        return ChaosStatus(
            active=True,
            fault_type=fault.fault_type,
            expires_in_seconds=max(0.0, self._expires_at - time.monotonic()),
        )


active_fault = _ActiveFault()


def build_chaos_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/__chaos", tags=["chaos"])

    def _require_chaos_mode() -> None:
        if not settings.chaos_mode:
            raise _ChaosDisabledError()

    @router.post("/inject", response_model=ChaosStatus, status_code=status.HTTP_201_CREATED)
    async def inject(data: ChaosInjectRequest) -> ChaosStatus:
        _require_chaos_mode()
        active_fault.set(data)
        log.info(
            "chaos_fault_injected",
            fault_type=data.fault_type.value,
            duration_seconds=data.duration_seconds,
        )
        return active_fault.status()

    @router.get("/status", response_model=ChaosStatus)
    async def get_status() -> ChaosStatus:
        return active_fault.status()

    @router.delete("/inject", response_model=ChaosStatus)
    async def clear() -> ChaosStatus:
        _require_chaos_mode()
        active_fault.clear()
        log.info("chaos_fault_cleared")
        return active_fault.status()

    return router


class _ChaosDisabledError(Exception):
    """Raised, not returned directly, so it goes through the same
    exception-handling path (and the same error envelope) as every other
    error in the service.
    """


class ChaosMiddleware(BaseHTTPMiddleware):
    """Applies whatever fault is currently active to business requests."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path.startswith(_EXEMPT_PATH_PREFIXES):
            return await call_next(request)

        fault = active_fault.current()
        if fault is None:
            return await call_next(request)

        request_id = getattr(request.state, "request_id", "req_unknown")

        if fault.fault_type == FaultType.LATENCY:
            await asyncio.sleep(fault.latency_ms / 1000)
            return await call_next(request)

        if fault.fault_type == FaultType.TIMEOUT:
            log.info("chaos_timeout_triggered", request_id=request_id)
            await asyncio.sleep(fault.timeout_seconds)
            return await call_next(request)

        if fault.fault_type == FaultType.HTTP_500:
            log.info("chaos_http_500_triggered", request_id=request_id)
            return _fault_response(request_id)

        if fault.fault_type == FaultType.RANDOM_FAILURE:
            if random.random() < fault.probability:
                log.info("chaos_random_failure_triggered", request_id=request_id)
                return _fault_response(request_id)
            return await call_next(request)

        return await call_next(request)


def _fault_response(request_id: str) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(
            code="CHAOS_INJECTED_FAILURE",
            message="Injected failure (chaos mode).",
            request_id=request_id,
        )
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=body.model_dump()
    )


def register_chaos_exception_handler(app: FastAPI) -> None:
    @app.exception_handler(_ChaosDisabledError)
    async def handle_chaos_disabled(request: Request, exc: _ChaosDisabledError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "req_unknown")
        body = ErrorResponse(
            error=ErrorDetail(
                code="CHAOS_MODE_DISABLED",
                message="Chaos endpoints are disabled (CHAOS_MODE is not set to true).",
                request_id=request_id,
            )
        )
        return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content=body.model_dump())
