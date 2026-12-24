"""Browser smoke test of the original authenticated API + console.

Run only with ENVIRONMENT=ci and an isolated disposable Postgres DB. Seeds
one fictional tenant, does not delete other tenants, and never uses real data.
"""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright
from sqlalchemy import text

import opspilot.domain.models  # noqa: F401
from opspilot.core.security import hash_password
from opspilot.db.base import Base
from opspilot.db.session import get_engine, get_session_factory
from opspilot.domain.models.enums import UserRole
from opspilot.domain.models.organization import Organization
from opspilot.domain.models.project import Project, Service
from opspilot.domain.models.user import User


async def seed(email: str, password: str) -> None:
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
    async with get_session_factory()() as session:
        org = Organization(name="Fictional browser test " + uuid.uuid4().hex)
        session.add(org)
        await session.flush()
        project = Project(org_id=org.id, name="Toy Commerce")
        session.add_all(
            [
                project,
                User(
                    org_id=org.id,
                    email=email,
                    role=UserRole.ADMIN,
                    hashed_password=hash_password(password),
                ),
            ]
        )
        await session.flush()
        session.add(Service(project_id=project.id, name="order-service"))
        await session.commit()
    await engine.dispose()


def main() -> None:
    if os.environ.get("ENVIRONMENT") != "ci" or not os.environ.get("DATABASE_URL"):
        raise SystemExit("CI-only smoke requires an isolated test DATABASE_URL.")
    email = "browser-" + uuid.uuid4().hex + "@example.com"
    password = "synthetic-browser-test"
    asyncio.run(seed(email, password))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    url = f"http://127.0.0.1:{port}"
    p = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "opspilot.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ]
    )
    try:
        for _ in range(100):
            try:
                if httpx.get(url + "/api/v1/health", timeout=1, trust_env=False).status_code == 200:
                    break
            except httpx.RequestError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Server did not become ready")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(accept_downloads=True)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "/incident-console")

            def sign_in():
                page.fill("#email", email)
                page.fill("#password", password)
                page.click("#login button")
                page.locator("#message").filter(has_text="Signed in.").wait_for()
                page.locator("#service option").first.wait_for(state="attached")

            sign_in()
            page.fill("#title", "Checkout dependency fault")
            page.click("#create")
            page.locator("#message").filter(has_text="Incident persisted.").wait_for()
            incident_id = page.input_value("#incidentId")
            page.click("#run")
            page.locator("#status").filter(has_text="awaiting_confirmation").wait_for()
            assert "HTTP 500" in page.locator("#evidence").inner_text()
            # Fresh browser page, then load server-side incident evidence and review.
            page.reload()
            sign_in()
            page.fill("#incidentId", incident_id)
            page.click("#load")
            page.locator("#status").filter(has_text="awaiting_confirmation").wait_for()
            page.fill("#note", "Reviewed synthetic evidence")
            page.click("#confirm")
            page.locator("#message").filter(has_text="Draft report and review persisted").wait_for()
            assert '"status": "confirmed"' in page.locator("#report").inner_text()
            with page.expect_download() as dl:
                page.click("#export")
            with Path(dl.value.path()).open() as f:
                assert json.load(f)["report"]["status"] == "confirmed"
            page.fill("#historyQuery", "checkout dependency")
            page.click("#search")
            page.locator("#message").filter(has_text="History search complete").wait_for()
            assert "Checkout dependency fault" in page.locator("#historyResults").inner_text()
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.click("#logout")
            page.locator("#login").wait_for()
            assert page.locator("#workspace").is_hidden()
            assert not errors, errors
            browser.close()
        print(
            "Authenticated browser smoke passed: login, create, pause, reload, review, export, logout, mobile."
        )
    finally:
        p.terminate()
        p.wait(timeout=15)


if __name__ == "__main__":
    main()
