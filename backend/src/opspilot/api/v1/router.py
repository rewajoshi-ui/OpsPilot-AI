"""Aggregates every api/v1/*.py router into one.

`main.py` mounts only this one router under `/api/v1`. Adding a new
resource later (incidents, auth, ...) means: write api/v1/incidents.py,
add one line here — main.py never changes.
"""

from fastapi import APIRouter

from opspilot.api.v1.health import router as health_router

api_router = APIRouter()
api_router.include_router(health_router)
