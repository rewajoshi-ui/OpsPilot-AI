"""Project API schemas.

`org_id` appears in `ProjectRead` but not in `ProjectUpdate` — a project's
owning organization is fixed at creation and never reassigned. That
immutability *is* the "project ownership" requirement: enforced by what
the API schema allows, not by a database constraint.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime
