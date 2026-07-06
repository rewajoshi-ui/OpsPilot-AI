"""Global exception handling.

Three cases are handled, and only these three — everything that can go
wrong in a request falls into one of them:

1. `AppError` — an error our own code raised deliberately (NotFoundError,
   ForbiddenError, ...). We know the right status code and message.
2. `RequestValidationError` — FastAPI/Pydantic rejected the request body
   or query params before our code even ran.
3. Anything else — a genuine bug. The client gets a generic 500 with no
   internal detail; the real exception is logged in full, server-side,
   with the request ID attached so it's findable.

Registered once in `main.py` via `register_exception_handlers(app)`.
"""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from opspilot.core.exceptions import AppError
from opspilot.core.logging import get_logger
from opspilot.schemas.errors import ErrorDetail, ErrorResponse

log = get_logger(__name__)


def _request_id(request: Request) -> str:
    # Always set by RequestIDMiddleware; the fallback only matters if a
    # handler somehow runs without that middleware (e.g. a misconfigured test).
    return getattr(request.state, "request_id", "req_unknown")


def _error_response(*, status_code: int, code: str, message: str, request_id: str) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message, request_id=request_id))
    return JSONResponse(status_code=status_code, content=body.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        request_id = _request_id(request)
        log.info(
            "app_error",
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
            request_id=request_id,
        )
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            request_id=request_id,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = _request_id(request)
        # exc.errors() is a list of Pydantic error dicts; collapse to one
        # readable message rather than exposing raw Pydantic internals.
        first_error = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first_error.get("loc", []))
        message = (
            f"{field}: {first_error.get('msg', 'invalid value')}" if field else "Invalid request."
        )
        log.info("validation_error", message=message, request_id=request_id)
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            message=message,
            request_id=request_id,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = _request_id(request)
        # This is the one place a full stack trace is logged — everything
        # above this handles known cases with a clear, deliberate message.
        log.error("unhandled_exception", request_id=request_id, exc_info=exc)
        return _error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_ERROR",
            message="An unexpected error occurred. If this persists, please report the request ID.",
            request_id=request_id,
        )
