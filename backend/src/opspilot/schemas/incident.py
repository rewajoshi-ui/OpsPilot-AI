"""Authenticated incident and review request contracts."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from opspilot.domain.models.enums import IncidentSeverity


class IncidentCreate(BaseModel):
    service_id: uuid.UUID
    title: str = Field(min_length=1, max_length=500)
    severity: IncidentSeverity


class InvestigationStart(BaseModel):
    scenario: Literal[
        "user-outage", "checkout-outage", "notification-outage", "healthy", "uncertain", "live"
    ]


class InvestigationReview(BaseModel):
    decision: Literal["confirmed", "rejected"]
    hypothesis_id: str = Field(min_length=1, max_length=60)
    note: str = Field(default="", max_length=250)
