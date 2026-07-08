"""Service (registry) API schemas.

Named `service.py` to match the domain model's name (`Service`, in
domain/models/project.py) — not to be confused with the `services/`
business-logic package. Same immutable-ownership pattern as Project:
`project_id` is set at creation and never reassigned.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None


class ServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime
