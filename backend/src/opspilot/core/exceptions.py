"""Application-level error hierarchy.

Route handlers and services raise these instead of returning error
responses by hand. One exception handler (core/error_handlers.py) turns
any AppError into the structured JSON envelope defined in
docs/architecture/Phase3-API-Contracts.md, Section 1.

Adding a new error kind: subclass AppError, set `status_code` and `code`.
Nothing else needs to change.
"""


class AppError(Exception):
    """Base class for all expected, handled application errors."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"


class UnauthorizedError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"


class AuthenticationError(AppError):
    """Login failed — unknown email, wrong password, or a soft-deleted
    account (which simply won't be found). Deliberately does not
    distinguish *which* of these occurred in its message: reporting
    "wrong password" vs "no such user" separately would let a caller
    enumerate valid email addresses.
    """

    status_code = 401
    code = "AUTHENTICATION_FAILED"


class InvalidTokenError(AppError):
    """A JWT was missing, expired, malformed, or the wrong type (e.g. an
    access token presented where a refresh token was expected). The
    message is always a generic, fixed string (see core/jwt.py) — never
    PyJWT's own exception text, which could describe internal details of
    why decoding failed.
    """

    status_code = 401
    code = "INVALID_TOKEN"


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"


class ValidationAppError(AppError):
    """Raised by our own code (e.g. an invalid pagination cursor).

    Distinct from FastAPI/Pydantic's built-in RequestValidationError, which
    is raised automatically for malformed request bodies/query params and
    handled separately (see core/error_handlers.py) — but both map to the
    same VALIDATION_ERROR code in the response so API consumers only ever
    see one error shape for "your request was invalid."
    """

    status_code = 422
    code = "VALIDATION_ERROR"
