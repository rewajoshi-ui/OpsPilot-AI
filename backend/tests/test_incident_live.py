"""End-to-end original backend against genuine loopback toy service HTTP calls."""

from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from demo.live_lab import services
from opspilot.agents.observations import probe_configured
from opspilot.core.config import CheckpointBackend, Environment, get_settings
from opspilot.db.session import get_db_session
from opspilot.domain.models.project import Project, Service
from opspilot.main import create_app
from tests.test_auth_permissions import accounts, login


async def test_live_probe_persisted_into_original_incident(db_session: AsyncSession) -> None:
    org, _other = await accounts(db_session)
    project = Project(org_id=org.id, name="Toy Commerce")
    db_session.add(project)
    await db_session.flush()
    service = Service(project_id=project.id, name="order-service")
    db_session.add(service)
    await db_session.commit()

    async def override() -> AsyncIterator[AsyncSession]:
        yield db_session

    with services() as ports:
        async with httpx.AsyncClient(trust_env=False) as http:
            injection = await http.post(
                f"http://127.0.0.1:{ports['user-service']}/__chaos/inject",
                json={"fault_type": "http_500", "duration_seconds": 20},
            )
            assert injection.status_code == 201 and injection.json()["active"], injection.text
        cfg = get_settings().model_copy(
            update={
                "environment": Environment.LOCAL,
                "chaos_mode": True,
                "checkpoint_backend": CheckpointBackend.POSTGRES,
                "user_service_url": f"http://127.0.0.1:{ports['user-service']}",
                "order_service_url": f"http://127.0.0.1:{ports['order-service']}",
                "notification_service_url": f"http://127.0.0.1:{ports['notification-service']}",
            }
        )
        app = create_app()
        app.dependency_overrides[get_db_session] = override
        app.dependency_overrides[get_settings] = lambda: cfg
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            tokens = await login(client, "admin@example.com", org)
            headers = {"Authorization": "Bearer " + tokens["access_token"]}
            eng = await login(client, "eng@example.com", org)
            eng_headers = {"Authorization": "Bearer " + eng["access_token"]}
            created = await client.post(
                "/api/v1/incidents",
                headers=headers,
                json={
                    "title": "Live checkout dependency failure",
                    "severity": "sev2",
                    "service_id": str(service.id),
                },
            )
            assert created.status_code == 201, created.text
            url = "/api/v1/incidents/" + created.json()["id"]
            assert (
                await client.post(
                    url + "/investigate", headers=eng_headers, json={"scenario": "live"}
                )
            ).status_code == 403
            response = await client.post(
                url + "/investigate", headers=headers, json={"scenario": "live"}
            )
            assert response.status_code == 200, response.text
            timeline = response.json()["timeline"]
            observed = next(e["payload"] for e in timeline if e["event_type"] == "agent_started")
            assert observed["source"] == "local_http_probe"
            assert [row["status"] for row in observed["observations"]] == [500, 502, 202]
            assert observed["observations"][1]["error_code"] == "UPSTREAM_SERVICE_ERROR"
            assert all(
                row["request_id"].startswith("opspilot-") for row in observed["observations"]
            )
            report = await client.post(
                url + "/review",
                headers=headers,
                json={"decision": "confirmed", "hypothesis_id": "user-dependency"},
            )
            assert report.status_code == 200, report.text
            assert report.json()["report"]["source"] == "local_http_probe"


def test_probe_rejects_external_origin_before_network() -> None:
    with pytest.raises(ValueError, match="Only configured localhost"):
        probe_configured(
            {
                "user-service": "http://example.com:80",
                "order-service": "http://127.0.0.1:8002",
                "notification-service": "http://127.0.0.1:8003",
            }
        )
