"""FastAPI entrypoint for order-service."""

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="OpsPilot toy service: order-service", version="0.1.0")


class HealthResponse(BaseModel):
    status: str
    service: str


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service="order-service")
