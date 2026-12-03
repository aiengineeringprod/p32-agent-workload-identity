"""Shared test helpers. Keys are generated per test run; none of them is a real secret."""

import time

import httpx

from app.config import FIXTURE_DIR, Settings

OPERATOR_KEY = "test-operator-key-acme-0123456789"
AUDITOR_KEY = "test-auditor-key-acme-0123456789"
PARTNER_KEY = "test-operator-key-partner-0123456789"
AUTH_KEYS = {
    OPERATOR_KEY: {"tenant_id": "acme-corp", "caller": "acme-platform", "role": "operator"},
    AUDITOR_KEY: {"tenant_id": "acme-corp", "caller": "acme-auditor", "role": "auditor"},
    PARTNER_KEY: {"tenant_id": "partner-co", "caller": "partner-platform", "role": "operator"},
}
RESEARCH = "spiffe://p32.test/agent/research-reader"
BILLING = "spiffe://p32.test/agent/billing-assistant"
PARTNER = "spiffe://p32.test/agent/partner-bot"
SELECTORS = {
    RESEARCH: {"k8s:namespace": "agents", "k8s:service_account": "research-reader", "image": "research-reader:1.4"},
    BILLING: {"k8s:namespace": "agents", "k8s:service_account": "billing-assistant", "image": "billing-assistant:2.0"},
    PARTNER: {"k8s:namespace": "partners", "k8s:service_account": "partner-bot", "image": "partner-bot:0.9"},
}


class FakeClock:
    """A controllable epoch clock. Tests advance it instead of sleeping."""

    def __init__(self, start: float | None = None):
        self.now = float(int(start if start is not None else time.time()))

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_settings(db_url: str, **overrides) -> Settings:
    base = {
        "database_url": db_url,
        "auth_keys": AUTH_KEYS,
        "registry_path": FIXTURE_DIR / "registry.json",
        "tenant_data_path": FIXTURE_DIR / "tenant_data.json",
        "fault_injection": True,
        "tool_deadline_ms": 1500,
        "read_attempt_timeout_ms": 300,
        "read_retries": 2,
    }
    base.update(overrides)
    return Settings(**base)


def headers(key: str = OPERATOR_KEY, **extra: str) -> dict[str, str]:
    return {"X-API-Key": key, **extra}


def token_body(agent: str = RESEARCH, tool: str = "read_ticket", task: str = "task-4711", **overrides) -> dict:
    body = {
        "agent_id": agent,
        "task_id": task,
        "tool": tool,
        "scopes": [],
        "ttl_seconds": 30,
        "purpose": "Summarise the ticket for the support lead",
        "attestation": {"selectors": SELECTORS.get(agent, {})},
    }
    body.update(overrides)
    return body


async def issue(client: httpx.AsyncClient, key: str = OPERATOR_KEY, **overrides) -> httpx.Response:
    return await client.post("/api/v1/tokens", json=token_body(**overrides), headers=headers(key))


async def invoke(
    client: httpx.AsyncClient, token: str, tool: str, arguments: dict, task: str = "task-4711", idem: str | None = None
) -> httpx.Response:
    extra = {"Authorization": f"Bearer {token}", "X-Task-Id": task}
    if idem:
        extra["Idempotency-Key"] = idem
    return await client.post(f"/api/v1/tools/{tool}/invoke", json={"arguments": arguments}, headers=extra)
