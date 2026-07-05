"""Request ID middleware.

Every request gets a request ID: reused from an incoming `X-Request-ID`
header if the caller supplied one (useful when another service calls us),
otherwise generated fresh. The ID is:

1. Stored on `request.state` so route handlers and exception handlers can read it.
2. Bound into structlog's context so every log line emitted while handling
   this request includes it automatically, with no need to pass it around.
3. Echoed back in the response header, so a user reporting a bug can hand
   us the exact ID to search logs for (Phase 3, Section 1).
"""

import uuid
from collections.abc import Awaitable, Callable

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"


def _generate_request_id() -> str:
    return f"req_{uuid.uuid4().hex[:16]}"


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or _generate_request_id()
        request.state.request_id = request_id

        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")

        response.headers[REQUEST_ID_HEADER] = request_id
        return response
