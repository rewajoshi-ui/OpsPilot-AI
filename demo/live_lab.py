"""Launch real, isolated repository toy services and capture an injected HTTP fault.

Run from repo root after installing demo/requirements.txt:
    python -m demo.live_lab --scenario user-outage
No external services, no account, no Docker. Bind to loopback ephemeral ports.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
from langgraph.types import Command

from .engine import Evidence, make_graph
from .observations import probe_local

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ("user-service", "order-service", "notification-service")
FAULTS = {
    "user-outage": "user-service",
    "checkout-outage": "order-service",
    "notification-outage": "notification-service",
    "healthy": None,
}


@contextmanager
def services() -> Iterator[dict[str, int]]:
    """Start only child processes created for this experiment; stop all on exit."""
    processes: list[subprocess.Popen[bytes]] = []
    reservations = []
    ports = {}
    for service in SERVICES:
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        reservations.append(sock)
        ports[service] = sock.getsockname()[1]
    try:
        for sock in reservations:
            sock.close()
        for service in SERVICES:
            module = service.replace("-", "_")
            # Existing toy services are self-contained modules in their own src paths.
            # Preserve Python import path for dependencies, but do not forward API keys.
            pythonpath = str(ROOT / "toy-services" / service / "src")
            if os.environ.get("PYTHONPATH"):
                pythonpath += os.pathsep + os.environ["PYTHONPATH"]
            env = {
                k: os.environ[k]
                for k in ("PATH", "HOME", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL")
                if k in os.environ
            }
            env.update(
                {
                    "PYTHONPATH": pythonpath,
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "ENVIRONMENT": "local",
                    "CHAOS_MODE": "true",
                    "LOG_LEVEL": "ERROR",
                    "SERVICE_NAME": service,
                    "PORT": str(ports[service]),
                    "USER_SERVICE_URL": f"http://127.0.0.1:{ports['user-service']}",
                    "ORDER_SERVICE_URL": f"http://127.0.0.1:{ports['order-service']}",
                    "NOTIFICATION_SERVICE_URL": f"http://127.0.0.1:{ports['notification-service']}",
                    "NO_PROXY": "127.0.0.1,localhost",
                }
            )
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        f"{module}.main:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(ports[service]),
                        "--log-level",
                        "warning",
                    ],
                    env=env,
                    cwd=ROOT / "demo",
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
        with httpx.Client(timeout=1, trust_env=False) as client:
            deadline = time.monotonic() + 15
            for service in SERVICES:
                while time.monotonic() < deadline:
                    try:
                        response = client.get(f"http://127.0.0.1:{ports[service]}/health")
                        if (
                            response.status_code == 200
                            and response.json().get("service") == service
                        ):
                            break
                    except (httpx.RequestError, ValueError):
                        pass
                    if any(process.poll() is not None for process in processes):
                        raise RuntimeError("A toy service exited before startup")
                    time.sleep(0.1)
                else:
                    raise RuntimeError(f"{service} did not start")
        yield ports
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def capture(scenario: str) -> list[Evidence]:
    with services() as ports:
        target = FAULTS[scenario]
        if target:
            with httpx.Client(timeout=3, trust_env=False) as client:
                response = client.post(
                    f"http://127.0.0.1:{ports[target]}/__chaos/inject",
                    json={"fault_type": "http_500", "duration_seconds": 20},
                )
                response.raise_for_status()
                if not response.json().get("active"):
                    raise RuntimeError("Fault did not activate")
        return probe_local(ports)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=FAULTS, default="user-outage")
    parser.add_argument("--review", action="store_true", help="Prompt for a human review decision")
    args = parser.parse_args()
    graph = make_graph()
    config = {"configurable": {"thread_id": "local-lab"}}
    state = graph.invoke(
        {
            "scenario": args.scenario,
            "source": "local_http_probe",
            "observations": capture(args.scenario),
        },
        config,
    )
    print(json.dumps({k: v for k, v in state.items() if not k.startswith("__")}, indent=2))
    if args.review and "__interrupt__" in state:
        print("Candidates: " + ", ".join(h["id"] for h in state["hypotheses"]))
        hypothesis = input("Choose a hypothesis ID: ").strip()
        if hypothesis not in {h["id"] for h in state["hypotheses"]}:
            raise SystemExit("Unknown hypothesis; no review recorded")
        decision = input("confirmed or rejected: ").strip()
        if decision not in {"confirmed", "rejected"}:
            raise SystemExit("Unknown decision; no review recorded")
        result = graph.invoke(
            Command(
                resume={
                    "decision": decision,
                    "hypothesis_id": hypothesis,
                    "note": input("Review note: ")[:250],
                }
            ),
            config,
        )
        print(json.dumps(result["report"], indent=2))


if __name__ == "__main__":
    main()
