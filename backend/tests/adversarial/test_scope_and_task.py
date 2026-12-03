"""Adversarial: scope escalation, tampered scope claims, task-binding violations and identity attacks."""

import base64
import json

import pytest

from tests.support import BILLING, PARTNER, PARTNER_KEY, RESEARCH, SELECTORS, headers, invoke, issue, token_body

pytestmark = pytest.mark.db


async def test_a_workload_cannot_ask_for_a_scope_the_tool_does_not_need(client):
    response = await issue(client, scopes=["payments.refund"])
    assert response.status_code == 403 and response.json()["error"]["code"] == "scope_escalation"
    response = await issue(client, scopes=["tickets.read", "customers.read"])
    assert response.status_code == 403 and response.json()["error"]["code"] == "scope_escalation"


async def test_a_workload_cannot_obtain_a_tool_outside_its_grant(client):
    assert (await issue(client, tool="issue_refund")).json()["error"]["code"] == "tool_not_permitted"
    assert (await issue(client, agent=BILLING, tool="read_ticket")).json()["error"]["code"] == "tool_not_permitted"


async def test_tampering_with_the_scope_claim_breaks_the_signature(client):
    token = (await issue(client)).json()["token"]
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["scope"] = "payments.refund"
    forged_payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    response = await invoke(client, f"{header}.{forged_payload}.{signature}", "read_ticket", {"ticket_id": "TCK-1001"})
    assert response.status_code == 401 and response.json()["error"]["code"] == "token_invalid"


async def test_a_validly_signed_token_without_the_tool_scope_is_insufficient(client, app):
    services = app.state.services
    claims = {
        "iss": services.settings.token_issuer,
        "sub": RESEARCH,
        "aud": "p32://tools/issue_refund",
        "iat": int(services.clock()),
        "exp": int(services.clock()) + 30,
        "jti": "narrow",
        "scope": "customers.read",
        "tenant_id": "acme-corp",
        "task_id": "task-4711",
        "tool": "issue_refund",
    }
    token = services.signer.sign(claims)
    response = await invoke(
        client,
        token,
        "issue_refund",
        {"customer_id": "CUS-1001", "amount_cents": 100, "reason": "scope test"},
        idem="scope-key-0001",
    )
    assert response.status_code == 403 and response.json()["error"]["code"] == "insufficient_scope"


async def test_a_token_is_bound_to_the_task_it_was_issued_for(client):
    token = (await issue(client, task="task-4711")).json()["token"]
    other = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001"}, task="task-9999")
    assert other.status_code == 403 and other.json()["error"]["code"] == "task_mismatch"
    missing = await client.post(
        "/api/v1/tools/read_ticket/invoke",
        json={"arguments": {"ticket_id": "TCK-1001"}},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert missing.status_code == 403 and missing.json()["error"]["code"] == "task_mismatch"


async def test_an_unregistered_spiffe_id_cannot_be_attested(client):
    response = await issue(client, agent="spiffe://p32.test/agent/ghost")
    assert response.status_code == 403 and response.json()["error"]["code"] == "unknown_identity"


async def test_a_wrong_selector_is_refused_and_the_value_is_not_echoed(client):
    bad = dict(SELECTORS[RESEARCH], image="evil-tools:6.6")
    response = await issue(client, attestation={"selectors": bad})
    assert response.status_code == 401 and response.json()["error"]["code"] == "attestation_failed"
    assert "evil-tools" not in response.text
    assert response.json()["error"]["message"].startswith("Workload selectors")


async def test_a_partner_key_cannot_mint_a_token_for_an_acme_workload(client):
    response = await client.post("/api/v1/tokens", json=token_body(agent=RESEARCH), headers=headers(PARTNER_KEY))
    assert response.status_code == 403 and response.json()["error"]["code"] == "tenant_mismatch"


async def test_the_partner_workload_is_bound_to_its_own_tenant_data(client):
    token = (
        await client.post(
            "/api/v1/tokens", json=token_body(agent=PARTNER, tool="read_ticket"), headers=headers(PARTNER_KEY)
        )
    ).json()["token"]
    acme_ticket = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001"})
    assert acme_ticket.status_code == 400 and acme_ticket.json()["error"]["code"] == "tool_arguments_invalid"
    own = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-2001"})
    assert own.status_code == 200


@pytest.mark.parametrize("settings_overrides", [{"identity_source": "azure_managed_identity"}])
async def test_the_azure_identity_path_refuses_in_fixture_mode(client):
    response = await issue(client)
    assert response.status_code == 503 and response.json()["error"]["code"] == "source_unavailable"
