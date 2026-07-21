"""Consistent error handling.

Same JSON error envelope as the backend
(docs/architecture/Phase3-API-Contracts.md, Section 1):
`{"error": {"code", "message", "request_id"}}`. Using the same shape
across every service — backend and toy services alike — matters here
specifically: a future AI agent correlating errors across services during
an investigation should not need a different parser per service.
"""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .logging_config import get_logger

log = get_logger(__name__)


class ServiceError(Exception):
    status_code: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class NotFoundError(ServiceError):
    status_code = 404
    code = "NOT_FOUND"


class UpstreamServiceError(ServiceError):
    """A downstream service call (e.g. order-service -> user-service)
    failed or timed out. Kept distinct from NotFoundError/generic 500s so
    logs and future investigations can tell "my own bug" apart from
    "a service I depend on is having a bad day."
    """

    status_code = 502
    code = "UPSTREAM_SERVICE_ERROR"


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "req_unknown")


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    async def handle_service_error(request: Request, exc: ServiceError) -> JSONResponse:
        request_id = _request_id(request)
        log.info("service_error", code=exc.code, message=exc.message, request_id=request_id)
        body = ErrorResponse(
            error=ErrorDetail(code=exc.code, message=exc.message, request_id=request_id)
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = _request_id(request)
        first_error = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first_error.get("loc", []))
        message = (
            f"{field}: {first_error.get('msg', 'invalid value')}"
            if field
            else "Invalid request."
        )
        log.info("validation_error", message=message, request_id=request_id)
        body = ErrorResponse(
            error=ErrorDetail(code="VALIDATION_ERROR", message=message, request_id=request_id)
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content=body.model_dump()
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = _request_id(request)
        log.error("unhandled_exception", request_id=request_id, exc_info=exc)
        body = ErrorResponse(
            error=ErrorDetail(
                code="INTERNAL_ERROR",
                message="An unexpected error occurred.",
                request_id=request_id,
            )
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=body.model_dump()
        )
