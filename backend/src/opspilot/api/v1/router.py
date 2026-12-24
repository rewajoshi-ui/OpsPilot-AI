"""Aggregates every api/v1/*.py router into one.

`main.py` mounts only this one router under `/api/v1`. Adding a new
resource later (incidents, auth, ...) means: write api/v1/incidents.py,
add one line here — main.py never changes.
"""

from fastapi import APIRouter, Depends

from opspilot.api.v1.permissions import authorize_management

from opspilot.api.v1.auth import router as auth_router
from opspilot.api.v1.health import router as health_router
from opspilot.api.v1.incidents import router as incidents_router
from opspilot.api.v1.organizations import router as organizations_router
from opspilot.api.v1.projects import router as projects_router
from opspilot.api.v1.services import router as services_router
from opspilot.api.v1.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(organizations_router, dependencies=[Depends(authorize_management)])
api_router.include_router(users_router, dependencies=[Depends(authorize_management)])
api_router.include_router(projects_router, dependencies=[Depends(authorize_management)])
api_router.include_router(services_router, dependencies=[Depends(authorize_management)])

api_router.include_router(incidents_router)
