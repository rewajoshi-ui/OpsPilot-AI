"""Authenticated, tenant-scoped incident workflow."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from opspilot.api.v1.dependencies import DbSession
from opspilot.api.v1.permissions import CurrentUser
from opspilot.core.config import Settings, get_settings
from opspilot.repositories.incident import IncidentRepository
from opspilot.schemas.incident import IncidentCreate, InvestigationReview, InvestigationStart
from opspilot.services.incident_service import IncidentService


def incident_service(
    session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> IncidentService:
    return IncidentService(IncidentRepository(session), settings)


Service = Annotated[IncidentService, Depends(incident_service)]
router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create(data: IncidentCreate, user: CurrentUser, service: Service) -> dict[str, Any]:
    return await service.create(user, data)


@router.get("/capabilities")
async def capabilities(user: CurrentUser, service: Service) -> dict[str, bool]:
    return service.capabilities(user)


@router.get("/history/search")
async def search(
    user: CurrentUser,
    service: Service,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
) -> dict[str, Any]:
    return await service.history(user, q, limit)


@router.get("/{incident_id}")
async def get(incident_id: uuid.UUID, user: CurrentUser, service: Service) -> dict[str, Any]:
    return await service.get(user, incident_id)


@router.post("/{incident_id}/investigate")
async def investigate(
    incident_id: uuid.UUID, data: InvestigationStart, user: CurrentUser, service: Service
) -> dict[str, Any]:
    return await service.investigate(user, incident_id, data.scenario)


@router.post("/{incident_id}/review")
async def review(
    incident_id: uuid.UUID, data: InvestigationReview, user: CurrentUser, service: Service
) -> dict[str, Any]:
    return await service.review(user, incident_id, data)
