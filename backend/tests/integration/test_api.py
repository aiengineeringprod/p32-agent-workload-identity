"""API contract and flow tests against a real PostgreSQL database (TEST_DATABASE_URL, name containing p32_test)."""

import pytest

from tests.support import AUDITOR_KEY, BILLING, PARTNER, PARTNER_KEY, RESEARCH, headers, invoke, issue, token_body

pytestmark = pytest.mark.db


async def test_liveness_readiness_and_the_key_set(client):
    assert (await client.get("/health/live")).json()["status"] == "ok"
    assert (await client.get("/health/ready")).json() == {"status": "ready", "database": "ok"}
    keys = (await client.get("/.well-known/jwks.json")).json()["keys"]
    assert keys and keys[0]["kid"] and "d" not in keys[0]  # public part only


async def test_identities_are_limited_to_the_callers_tenant(client):
    acme = {i["spiffe_id"] for i in (await client.get("/api/v1/identities", headers=headers())).json()}
    partner = {i["spiffe_id"] for i in (await client.get("/api/v1/identities", headers=headers(PARTNER_KEY))).json()}
    assert acme == {RESEARCH, BILLING} and partner == {PARTNER}


async def test_the_tool_catalogue_states_audience_and_scope(client):
    tools = {t["name"]: t for t in (await client.get("/api/v1/tools", headers=headers())).json()}
    assert tools["issue_refund"]["audience"] == "p32://tools/issue_refund"
    assert tools["issue_refund"]["requires_idempotency_key"] is True
    assert tools["read_ticket"]["required_scope"] == "tickets.read"


async def test_issuance_clamps_ttl_returns_claims_and_three_lifecycle_stages(client):
    response = await issue(client, ttl_seconds=300)
    assert response.status_code == 201
    body = response.json()
    assert body["ttl_applied"] == 120  # the registry's maximum for research-reader
    assert body["claims"]["aud"] == "p32://tools/read_ticket" and body["claims"]["scope"] == ["tickets.read"]
    assert [s["stage"] for s in body["lifecycle"]] == ["requested", "attested", "issued"]
    assert body["token"].count(".") == 2


async def test_a_bound_token_reads_a_ticket_and_the_use_is_recorded(client):
    token = (await issue(client)).json()["token"]
    response = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001"})
    assert response.status_code == 200
    assert response.json()["result"]["ticket"]["ticket_id"] == "TCK-1001"
    listing = (await client.get("/api/v1/tokens", headers=headers(AUDITOR_KEY))).json()
    assert listing[0]["use_count"] == 1 and listing[0]["status"] == "active"


async def test_customer_reads_are_minimised(client):
    token = (await issue(client, tool="read_customer_record", agent=RESEARCH)).json()["token"]
    response = await invoke(client, token, "read_customer_record", {"customer_id": "CUS-1001"})
    record = response.json()["result"]["customer"]
    assert set(record) == {"customer_id", "name", "plan", "status"}


async def test_a_transient_read_timeout_is_retried_within_the_deadline(client):
    token = (await issue(client)).json()["token"]
    response = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001", "fault": "timeout_once"})
    assert response.status_code == 200 and response.json()["attempts"] == 2


async def test_a_persistent_read_timeout_is_a_retryable_504(client):
    token = (await issue(client)).json()["token"]
    response = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001", "fault": "timeout_always"})
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "dependency_timeout"
    assert response.json()["error"]["retryable"] is True


async def test_a_refund_replays_for_the_same_key_and_conflicts_for_a_different_body(client):
    token = (await issue(client, agent=BILLING, tool="issue_refund")).json()["token"]
    args = {"customer_id": "CUS-1001", "amount_cents": 1500, "reason": "duplicate charge"}
    first = await invoke(client, token, "issue_refund", args, idem="refund-key-0001")
    again = await invoke(client, token, "issue_refund", args, idem="refund-key-0001")
    assert first.status_code == 200 and first.json()["outcome"] == "succeeded"
    assert again.json()["outcome"] == "replayed"
    assert again.json()["result"]["refund"]["refund_id"] == first.json()["result"]["refund"]["refund_id"]
    other = await invoke(client, token, "issue_refund", args | {"amount_cents": 2000}, idem="refund-key-0001")
    assert other.status_code == 409 and other.json()["error"]["code"] == "idempotency_conflict"


async def test_a_refund_without_an_idempotency_key_is_refused(client):
    token = (await issue(client, agent=BILLING, tool="issue_refund")).json()["token"]
    response = await invoke(
        client, token, "issue_refund", {"customer_id": "CUS-1001", "amount_cents": 100, "reason": "duplicate charge"}
    )
    assert response.status_code == 400 and response.json()["error"]["code"] == "idempotency_key_required"


async def test_an_unknown_outcome_is_reconciled_without_a_second_posting(client):
    token = (await issue(client, agent=BILLING, tool="issue_refund")).json()["token"]
    args = {"customer_id": "CUS-1001", "amount_cents": 900, "reason": "service credit", "fault": "timeout_after_commit"}
    lost = await invoke(client, token, "issue_refund", args, idem="refund-key-0002")
    assert lost.status_code == 502 and lost.json()["error"]["code"] == "unknown_remote_outcome"
    assert lost.json()["error"]["retryable"] is False
    reconciled = await invoke(client, token, "issue_refund", args, idem="refund-key-0002")
    assert reconciled.json()["outcome"] == "replayed"
    fresh = await invoke(
        client,
        token,
        "issue_refund",
        {"customer_id": "CUS-1001", "amount_cents": 100, "reason": "another credit"},
        idem="refund-key-0003",
    )
    assert reconciled.json()["result"]["refund"]["refund_id"] == "RFD-00001"
    assert fresh.json()["result"]["refund"]["refund_id"] == "RFD-00002"


@pytest.mark.parametrize("settings_overrides", [{"fault_injection": False}])
async def test_fault_names_are_refused_when_injection_is_off(client):
    token = (await issue(client)).json()["token"]
    response = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001", "fault": "timeout_once"})
    assert response.status_code == 400 and response.json()["error"]["code"] == "fault_injection_disabled"


async def test_audit_is_tenant_scoped_and_lists_issuance(client):
    await issue(client)
    acme = (await client.get("/api/v1/audit", headers=headers(AUDITOR_KEY))).json()
    assert any(row["action"] == "token.issue" and row["decision"] == "allow" for row in acme)
    partner = (await client.get("/api/v1/audit", headers=headers(PARTNER_KEY))).json()
    assert partner == []


async def test_auditors_cannot_issue_tokens(client):
    response = await client.post("/api/v1/tokens", json=token_body(), headers=headers(AUDITOR_KEY))
    assert response.status_code == 403 and response.json()["error"]["code"] == "role_forbidden"


async def test_operations_and_knowledge_routes(client):
    metrics = await client.get("/metrics", headers=headers(AUDITOR_KEY))
    assert "p32_tokens_issued" in metrics.text
    module = await client.get("/api/v1/code/policy")
    assert module.status_code == 200 and "def evaluate" in module.json()["source"]
    assert (await client.get("/api/v1/code/unlisted")).status_code == 404


async def test_openapi_documents_every_operation_with_a_summary(client):
    spec = (await client.get("/openapi.json")).json()
    assert "/api/v1/tokens" in spec["paths"] and "/api/v1/tools/{tool}/invoke" in spec["paths"]
    for methods in spec["paths"].values():
        for operation in methods.values():
            assert operation.get("summary")
