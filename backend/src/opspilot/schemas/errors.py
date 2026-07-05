"""Shared error response models.

Every error response returned by the API — expected (AppError) or
unexpected (uncaught exception) — has this exact shape. One shape means
API consumers write one error-parsing code path, not one per endpoint.
"""

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
