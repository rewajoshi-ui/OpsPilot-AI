"""Real Postgres API tests; no authentication dependency override."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot.core.config import CheckpointBackend, get_settings
from opspilot.db.session import get_db_session
from opspilot.domain.models.project import Project, Service
from opspilot.main import create_app
from tests.test_auth_permissions import accounts, login


@pytest.mark.parametrize(
    "checkpoint_backend", [CheckpointBackend.MEMORY, CheckpointBackend.POSTGRES]
)
async def test_persisted_investigation_and_restart(
    db_session: AsyncSession, checkpoint_backend: CheckpointBackend
) -> None:
    settings = get_settings().model_copy(update={"checkpoint_backend": checkpoint_backend})
    a, b = await accounts(db_session)
    project = Project(org_id=a.id, name="Checkout")
    db_session.add(project)
    await db_session.flush()
    service = Service(project_id=project.id, name="order-service")
    db_session.add(service)
    await db_session.commit()

    async def override() -> AsyncIterator[AsyncSession]:
        yield db_session

    app = create_app()
    app.dependency_overrides[get_db_session] = override
    app.dependency_overrides[get_settings] = lambda: settings
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        console = await client.get("/incident-console")
        assert console.status_code == 200 and "Authenticated" in console.text.title()
        tokens = await login(client, "eng@example.com", a)
        headers = {"Authorization": "Bearer " + tokens["access_token"]}
        other = await login(client, "admin@example.com", b)
        cross = {"Authorization": "Bearer " + other["access_token"]}
        request = {"service_id": str(service.id), "title": "Checkout fails", "severity": "sev2"}
        assert (await client.post("/api/v1/incidents", json=request)).status_code == 401
        assert (
            await client.post("/api/v1/incidents", json=request, headers=cross)
        ).status_code == 404
        response = await client.post("/api/v1/incidents", json=request, headers=headers)
        assert response.status_code == 201, response.text
        iid = response.json()["id"]
        url = f"/api/v1/incidents/{iid}"
        assert (await client.get(url, headers=cross)).status_code == 404
        review = {"hypothesis_id": "user-dependency", "decision": "confirmed", "note": "correlated"}
        assert (await client.post(url + "/review", json=review, headers=headers)).status_code == 409
        response = await client.post(
            url + "/investigate", json={"scenario": "user-outage"}, headers=headers
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "awaiting_confirmation"
        assert response.json()["report"] is None
        if checkpoint_backend == CheckpointBackend.POSTGRES:
            start = next(
                e for e in response.json()["timeline"] if e["event_type"] == "agent_started"
            )
            tid = start["payload"]["thread_id"]
            count = (
                await db_session.execute(
                    text("SELECT count(*) FROM checkpoints WHERE thread_id=:tid"), {"tid": tid}
                )
            ).scalar_one()
            assert count > 0
        assert (
            await client.post(url + "/investigate", json={"scenario": "healthy"}, headers=headers)
        ).status_code == 409
        assert (await client.post(url + "/review", json=review, headers=cross)).status_code == 404
        assert (
            await client.post(
                url + "/review", json={**review, "hypothesis_id": "bad"}, headers=headers
            )
        ).status_code == 422

    # New app instance, separate graph rebuilt from persisted event evidence.
    fresh_app = create_app()
    fresh_app.dependency_overrides[get_db_session] = override
    fresh_app.dependency_overrides[get_settings] = lambda: settings
    async with AsyncClient(
        transport=ASGITransport(app=fresh_app), base_url="http://test"
    ) as client:
        response = await client.get(url, headers=headers)
        assert response.json()["status"] == "awaiting_confirmation"
        response = await client.post(url + "/review", json=review, headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["report"]["status"] == "confirmed"
        assert response.json()["status"] == "investigating"
        assert response.json()["report"]["evidence_ids"] == ["E1", "E2"]
        assert (await client.post(url + "/review", json=review, headers=headers)).status_code == 409
        persisted = (await client.get(url, headers=headers)).json()
        assert persisted["report"]["review_note"] == "correlated"
        assert any(e["event_type"] == "hypothesis_confirmed" for e in persisted["timeline"])
        match = await client.get(
            "/api/v1/incidents/history/search",
            headers=headers,
            params={"q": "checkout user dependency"},
        )
        assert match.status_code == 200, match.text
        assert match.json()["method"] == "hashed-token-cosine"
        assert match.json()["matches"][0]["incident_id"] == iid
        other_match = await client.get(
            "/api/v1/incidents/history/search",
            headers=cross,
            params={"q": "checkout user dependency"},
        )
        assert other_match.json()["matches"] == []
        unrelated = await client.get(
            "/api/v1/incidents/history/search", headers=headers, params={"q": "qzxmxyzzy"}
        )
        assert unrelated.json()["matches"] == []
