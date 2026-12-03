"""Replays fixtures/scenarios.json and measures issuance and invocation latency against a running API.

Usage: P32_API_KEY=... python3 eval/benchmark.py http://127.0.0.1:8232 eval/results.json [iterations]

The scenario replay is a regression check: every step must return the expected status or error code.
The latency run is sequential (concurrency 1) on the declared workload: issue a token, then read a ticket.
Results describe this environment only. They are not a production benchmark.
"""

import json
import os
import platform
import statistics
import sys
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
AGENTS = {
    "research-reader": {"spiffe_id": "spiffe://p32.test/agent/research-reader",
                        "selectors": {"k8s:namespace": "agents", "k8s:service_account": "research-reader",
                                      "image": "research-reader:1.4"}},
    "billing-assistant": {"spiffe_id": "spiffe://p32.test/agent/billing-assistant",
                          "selectors": {"k8s:namespace": "agents", "k8s:service_account": "billing-assistant",
                                        "image": "billing-assistant:2.0"}},
    "ghost": {"spiffe_id": "spiffe://p32.test/agent/ghost", "selectors": {}},
}


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * len(ordered)) - 1))
    return ordered[index]


def issue_body(agent: str, tool: str, task: str, ttl: int, scopes: list[str]) -> dict:
    return {"agent_id": AGENTS[agent]["spiffe_id"], "task_id": task, "tool": tool, "scopes": scopes,
            "ttl_seconds": ttl, "purpose": "Scenario replay for the regression evaluation",
            "attestation": {"selectors": AGENTS[agent]["selectors"]}}


def code_of(response: httpx.Response) -> str:
    return "ok" if response.status_code < 300 else response.json()["error"]["code"]


def replay(client: httpx.Client, scenarios: dict) -> list[dict]:
    # Idempotency keys persist in the database, so each replay run suffixes them to stay repeatable.
    run = uuid.uuid4().hex[:8]
    results = []
    for scenario in scenarios["scenarios"]:
        token = None
        passed = True
        observed = []
        for step in scenario["steps"]:
            if step["action"] == "wait":
                time.sleep(step["seconds"])
                continue
            if step["action"] == "issue":
                response = client.post("/api/v1/tokens", json=issue_body(
                    step["agent"], step["tool"], step["task"], step.get("ttl_seconds", 30), step.get("scopes", [])))
                token = response.json().get("token") if response.status_code < 300 else token
            else:
                headers = {"Authorization": f"Bearer {token}", "X-Task-Id": step["task"]}
                if step.get("idempotency_key"):
                    headers["Idempotency-Key"] = f"{step['idempotency_key']}-{run}"
                response = client.post(f"/api/v1/tools/{step['tool']}/invoke",
                                       json={"arguments": step["arguments"]}, headers=headers)
            outcome = code_of(response)
            observed.append(outcome)
            if outcome != step["expect"]:
                passed = False
        results.append({"id": scenario["id"], "passed": passed, "observed": observed})
    return results


def latency_run(client: httpx.Client, iterations: int) -> dict:
    issue_ms, invoke_ms = [], []
    for index in range(iterations):
        start = time.perf_counter()
        response = client.post("/api/v1/tokens", json=issue_body("research-reader", "read_ticket",
                                                                 f"task-bench-{index:04d}", 60, []))
        issue_ms.append((time.perf_counter() - start) * 1000)
        token = response.json()["token"]
        start = time.perf_counter()
        client.post("/api/v1/tools/read_ticket/invoke", json={"arguments": {"ticket_id": "TCK-1001"}},
                    headers={"Authorization": f"Bearer {token}", "X-Task-Id": f"task-bench-{index:04d}"})
        invoke_ms.append((time.perf_counter() - start) * 1000)

    def summary(values: list[float]) -> dict:
        return {"p50_ms": round(percentile(values, 50), 2), "p95_ms": round(percentile(values, 95), 2),
                "p99_ms": round(percentile(values, 99), 2), "mean_ms": round(statistics.fmean(values), 2)}

    total_seconds = (sum(issue_ms) + sum(invoke_ms)) / 1000
    return {"iterations": iterations, "concurrency": 1, "issue": summary(issue_ms), "invoke_read": summary(invoke_ms),
            "pairs_per_second": round(iterations / total_seconds, 2)}


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8232"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "eval" / "results.json"
    iterations = int(sys.argv[3]) if len(sys.argv) > 3 else 200
    key = os.environ["P32_API_KEY"]
    scenarios = json.loads((ROOT / "fixtures" / "scenarios.json").read_text())
    with httpx.Client(base_url=base, headers={"X-API-Key": key}, timeout=10) as client:
        replayed = replay(client, scenarios)
        latency = latency_run(client, iterations)
    report = {
        "service": "p32-agent-workload-identity",
        "environment": {"mode": "fixture", "python": platform.python_version(), "host": platform.system(),
                        "api": "uvicorn, one worker, loopback", "database": "PostgreSQL on loopback"},
        "scenario_replay": {"total": len(replayed), "passed": sum(r["passed"] for r in replayed), "results": replayed},
        "latency": latency,
        "note": "Local, single-client measurement in fixture mode. Not a production or cloud benchmark.",
    }
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"replay": f"{report['scenario_replay']['passed']}/{report['scenario_replay']['total']}",
                      "latency": latency}, indent=2))


if __name__ == "__main__":
    main()
