"""Health check endpoint.

Deliberately the only route implemented in the repository-foundation
milestone — it exists so `docker compose up` produces something verifiably
running end-to-end (container starts, responds over HTTP) before any real
business logic exists. Also doubles as the target for Docker's
HEALTHCHECK and, later, a load balancer's health probe.
"""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    from opspilot import __version__

    return HealthResponse(status="ok", service="opspilot-backend", version=__version__)
