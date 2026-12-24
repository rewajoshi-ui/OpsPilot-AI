"""Synthetic fixtures and optional probes of the repository's local toy services."""

from __future__ import annotations

import time
import uuid
from urllib.parse import urlsplit

import httpx

from .investigation import Evidence

SCENARIOS = {
    "user-outage": "User lookup outage prevents checkout",
    "checkout-outage": "Checkout service fails with healthy user lookup",
    "notification-outage": "Orders succeed but notifications degrade",
    "healthy": "All sampled business probes respond successfully",
    "uncertain": "Checkout failure without corroborating dependency failure",
}

ENDPOINTS = [
    ("user-service", "GET", "/users/u1", 8001, None),
    (
        "order-service",
        "POST",
        "/orders",
        8002,
        {"user_id": "u1", "items": [{"product_id": "demo-product", "quantity": 1}]},
    ),
    (
        "notification-service",
        "POST",
        "/notifications/email",
        8003,
        {"to": "demo@example.com", "subject": "OpsPilot probe", "body": "Synthetic test only."},
    ),
]


def fixture(scenario: str) -> list[Evidence]:
    # IDs, latency timings and responses are fabricated fixtures, never live metrics.
    codes = {
        "user-outage": [
            (500, "CHAOS_INJECTED_FAILURE"),
            (502, "UPSTREAM_SERVICE_ERROR"),
            (202, ""),
        ],
        "checkout-outage": [(200, ""), (500, "CHAOS_INJECTED_FAILURE"), (202, "")],
        "notification-outage": [(200, ""), (201, ""), (500, "CHAOS_INJECTED_FAILURE")],
        "healthy": [(200, ""), (201, ""), (202, "")],
        "uncertain": [(200, ""), (502, "UPSTREAM_SERVICE_ERROR"), (200, "")],
    }[scenario]
    return [
        {
            "id": f"E{i + 1}",
            "service": service,
            "method": method,
            "path": path,
            "status": codes[i][0],
            "latency_ms": 12.0 + 4 * i,
            "request_id": f"fixture-{i + 1}",
            "error_code": codes[i][1],
            "source": "synthetic_fixture",
        }
        for i, (service, method, path, _port, _payload) in enumerate(ENDPOINTS)
    ]


def probe_local(ports: dict[str, int] | None = None) -> list[Evidence]:
    """Probe only localhost toy services, never user-supplied hosts.

    Uses an actual synthetic order and fake notification. Rejects unexpected health
    identity before exercising business endpoints. No fault-injection is done here.
    """
    actual_ports = ports or {service: port for service, _, _, port, _ in ENDPOINTS}
    return probe_configured(
        {service: f"http://127.0.0.1:{port}" for service, port in actual_ports.items()}
    )


def probe_configured(urls: dict[str, str]) -> list[Evidence]:
    """Only exact localhost or named Compose toy services, with health identity checks."""
    expected = {service for service, _, _, _, _ in ENDPOINTS}
    if set(urls) != expected:
        raise ValueError("All three local toy services must be configured.")
    for service, url in urls.items():
        parsed = urlsplit(url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"localhost", "127.0.0.1", service}
            or not parsed.port
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Only configured localhost or named toy service origins are permitted."
            )
    urls = {service: url.rstrip("/") for service, url in urls.items()}
    observations: list[Evidence] = []
    with httpx.Client(timeout=8, follow_redirects=False, trust_env=False) as client:
        # Verify the exact toy-service identities first.
        for service, _, _, _, _ in ENDPOINTS:
            health = client.get(urls[service] + "/health")
            if health.status_code != 200 or health.json().get("service") != service:
                raise ValueError(f"Unexpected local toy service identity: expected {service}")
        for i, (service, method, path, _port, payload) in enumerate(ENDPOINTS):
            start = time.perf_counter()
            request_id = "opspilot-" + uuid.uuid4().hex[:12]
            status, error_code = None, ""
            try:
                response = client.request(
                    method,
                    urls[service] + path,
                    json=payload,
                    headers={"X-Request-ID": request_id},
                )
                status = response.status_code
                request_id = response.headers.get("X-Request-ID", request_id)
                if status >= 400:
                    try:
                        error = response.json().get("error", {})
                        error_code = str(error.get("code", ""))[:80]
                    except (ValueError, AttributeError):
                        error_code = "UNPARSED_ERROR"
            except httpx.RequestError as exc:
                error_code = type(exc).__name__
            observations.append(
                {
                    "id": f"E{i + 1}",
                    "service": service,
                    "method": method,
                    "path": path,
                    "status": status,
                    "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                    "request_id": request_id,
                    "error_code": error_code,
                    "source": "local_http_probe",
                }
            )
    return observations
