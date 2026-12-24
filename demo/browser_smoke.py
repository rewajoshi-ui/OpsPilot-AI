"""Real browser smoke test of standalone OpsPilot demo; run from repo root."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright


def main() -> None:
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
            "demo.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ]
    )
    try:
        for _ in range(100):
            try:
                if httpx.get(url + "/api/scenarios", timeout=1, trust_env=False).status_code == 200:
                    break
            except httpx.RequestError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Server did not become ready")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(accept_downloads=True)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url)
            page.select_option("#scenario", "user-outage")
            page.click("#run")
            page.locator("#message").filter(has_text="paused for human review").wait_for()
            assert "HTTP 500" in page.locator("#evidence-list").inner_text()
            assert "User lookup dependency failure" in page.locator("#hypotheses").inner_text()
            assert page.locator("#export").is_disabled()
            page.fill("#note", "Browser test reviewer")
            page.click("#confirm")
            page.locator("#report").filter(has_text="Status: confirmed").wait_for()
            with page.expect_download() as dl:
                page.click("#export")
            with Path(dl.value.path()).open() as f:
                assert json.load(f)["report"]["status"] == "confirmed"
            page.select_option("#scenario", "notification-outage")
            page.click("#run")
            page.locator("#message").filter(has_text="paused for human review").wait_for()
            page.click("#reject")
            page.locator("#report").filter(has_text="Status: rejected").wait_for()
            page.select_option("#scenario", "healthy")
            page.click("#run")
            page.locator("#report").filter(has_text="Status: no_hypothesis").wait_for()
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            browser.close()
        print("Standalone browser smoke passed: review, export, reject, healthy, mobile.")
    finally:
        p.terminate()
        p.wait(timeout=15)


if __name__ == "__main__":
    main()
