"""Tenant-scoped incident lifecycle; immutable evidence and report in PostgreSQL.

The graph supports real PostgreSQL checkpoints or deterministic replay of stored
inputs in memory mode. Incident evidence and draft reports persist separately.
"""

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from langgraph.types import Command

from opspilot.agents.graph import graph_session
from opspilot.agents.observations import fixture
from opspilot.core.config import CheckpointBackend, Settings
from opspilot.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from opspilot.domain.models.enums import IncidentEventType, IncidentStatus, ReportStatus
from opspilot.domain.models.incident import Incident, IncidentEvent
from opspilot.domain.models.report import Report
from opspilot.domain.models.user import User
from opspilot.repositories.incident import IncidentRepository
from opspilot.schemas.incident import IncidentCreate, InvestigationReview


class IncidentService:
    def __init__(self, incidents: IncidentRepository, settings: Settings) -> None:
        self._incidents = incidents
        self._settings = settings

    async def _get(self, incident_id: uuid.UUID, user: User, lock: bool = False) -> Incident:
        incident = await self._incidents.scoped(incident_id, user.org_id, lock)
        if incident is None:
            raise NotFoundError("Incident not found.")
        return incident

    def _event(
        self, incident: Incident, event_type: IncidentEventType, payload: dict[str, Any]
    ) -> None:
        self._incidents.add_event(
            IncidentEvent(
                incident_id=incident.id,
                event_type=event_type,
                payload=payload,
                created_at=datetime.now(UTC),
            )
        )

    async def _view(self, incident: Incident) -> dict[str, Any]:
        events = await self._incidents.events(incident.id)
        report = await self._incidents.report(incident.id)
        return {
            "id": str(incident.id),
            "service_id": str(incident.service_id),
            "title": incident.title,
            "severity": incident.severity.value,
            "status": incident.status.value,
            "reported_by": str(incident.reported_by) if incident.reported_by else None,
            "timeline": [
                {
                    "id": str(e.id),
                    "event_type": e.event_type.value,
                    "created_at": e.created_at.isoformat(),
                    "payload": e.payload,
                }
                for e in events
            ],
            "report": json.loads(report.content) if report else None,
        }

    async def create(self, user: User, data: IncidentCreate) -> dict[str, Any]:
        if not await self._incidents.service_in_org(data.service_id, user.org_id):
            raise NotFoundError("Service not found.")
        incident = Incident(
            id=uuid.uuid4(),
            service_id=data.service_id,
            reported_by=user.id,
            title=data.title,
            severity=data.severity,
            status=IncidentStatus.OPEN,
        )
        self._incidents.add(incident)
        self._event(
            incident, IncidentEventType.STATUS_CHANGE, {"status": "open", "actor": str(user.id)}
        )
        await self._incidents.commit()
        return await self._view(incident)

    async def get(self, user: User, incident_id: uuid.UUID) -> dict[str, Any]:
        return await self._view(await self._get(incident_id, user))

    async def investigate(
        self, user: User, incident_id: uuid.UUID, scenario: str
    ) -> dict[str, Any]:
        incident = await self._get(incident_id, user, lock=True)
        events = await self._incidents.events(incident.id)
        if incident.status != IncidentStatus.OPEN or any(
            e.event_type == IncidentEventType.AGENT_STARTED for e in events
        ):
            raise ConflictError("Investigation already started.")
        inputs = {
            "scenario": scenario,
            "source": "synthetic_fixture",
            "observations": fixture(scenario),
        }
        # A unique checkpoint ID is persisted only if the incident transaction completes.
        thread_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": thread_id}}
        async with graph_session(self._settings) as graph:
            state = await graph.ainvoke(inputs, config)
        self._event(
            incident,
            IncidentEventType.AGENT_STARTED,
            {
                **inputs,
                "thread_id": thread_id,
                "checkpoint_backend": self._settings.checkpoint_backend.value,
            },
        )
        if "__interrupt__" in state:
            incident.status = IncidentStatus.AWAITING_CONFIRMATION
            self._event(
                incident,
                IncidentEventType.HYPOTHESIS_PROPOSED,
                {
                    "hypotheses": state["hypotheses"],
                    "evidence": state["evidence"],
                    "plan": state["plan"],
                },
            )
        else:
            incident.status = IncidentStatus.OPEN
            self._incidents.add_report(
                Report(
                    incident_id=incident.id,
                    content=json.dumps(state["report"]),
                    status=ReportStatus.DRAFT,
                )
            )
        self._event(incident, IncidentEventType.STATUS_CHANGE, {"status": incident.status.value})
        await self._incidents.commit()
        return await self._view(incident)

    async def review(
        self, user: User, incident_id: uuid.UUID, data: InvestigationReview
    ) -> dict[str, Any]:
        incident = await self._get(incident_id, user, lock=True)
        if incident.status != IncidentStatus.AWAITING_CONFIRMATION:
            raise ConflictError("Incident is not awaiting review.")
        events = await self._incidents.events(incident.id)
        started = next(
            (event for event in events if event.event_type == IncidentEventType.AGENT_STARTED), None
        )
        proposed = next(
            (
                event
                for event in events
                if event.event_type == IncidentEventType.HYPOTHESIS_PROPOSED
            ),
            None,
        )
        if started is None or proposed is None:
            raise ConflictError("Review evidence unavailable.")
        if data.hypothesis_id not in {h["id"] for h in proposed.payload["hypotheses"]}:
            raise ValidationAppError("Hypothesis does not belong to this incident.")
        original_backend = started.payload.get("checkpoint_backend", "memory")
        if original_backend != self._settings.checkpoint_backend.value:
            raise ConflictError("Restore the original checkpoint backend before reviewing.")
        thread_id = started.payload.get("thread_id", str(incident.id))
        config = {"configurable": {"thread_id": thread_id}}
        async with graph_session(self._settings) as graph:
            if self._settings.checkpoint_backend == CheckpointBackend.POSTGRES:
                snapshot = await graph.aget_state(config)
                paused = snapshot.values
                pending = snapshot.next == ("review",)
                # Checkpoint and incident rows use separate DB transactions. Recover if
                # graph completed but the incident report transaction failed.
                if not pending:
                    if (
                        paused.get("report")
                        and paused.get("review") == data.model_dump()
                        and paused.get("hypotheses") == proposed.payload["hypotheses"]
                    ):
                        result = paused
                    else:
                        raise ConflictError(
                            "Checkpoint unavailable or already reviewed differently."
                        )
                else:
                    if paused.get("hypotheses") != proposed.payload["hypotheses"]:
                        raise ConflictError("Checkpoint does not match saved hypotheses.")
                    result = await graph.ainvoke(Command(resume=data.model_dump()), config)
            else:
                inputs = {k: started.payload[k] for k in ("scenario", "source", "observations")}
                paused = await graph.ainvoke(inputs, config)
                if (
                    "__interrupt__" not in paused
                    or paused["hypotheses"] != proposed.payload["hypotheses"]
                ):
                    raise ConflictError(
                        "Investigation rules changed; do not confirm stale hypotheses."
                    )
                result = await graph.ainvoke(Command(resume=data.model_dump()), config)
        typ = (
            IncidentEventType.HYPOTHESIS_CONFIRMED
            if data.decision == "confirmed"
            else IncidentEventType.HYPOTHESIS_REJECTED
        )
        self._event(incident, typ, {**data.model_dump(), "actor": str(user.id)})
        self._incidents.add_report(
            Report(
                incident_id=incident.id,
                content=json.dumps(result["report"]),
                status=ReportStatus.DRAFT,
            )
        )
        # Confirming a probable cause is not proof the underlying service has recovered.
        incident.status = (
            IncidentStatus.INVESTIGATING if data.decision == "confirmed" else IncidentStatus.OPEN
        )
        self._event(incident, IncidentEventType.STATUS_CHANGE, {"status": incident.status.value})
        await self._incidents.commit()
        return await self._view(incident)
