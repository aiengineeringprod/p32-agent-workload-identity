"""Adversarial: expiry, audience mismatch and forged or altered tokens. Each attack must be refused."""

import base64
import json

import jwt
import pytest

from tests.support import BILLING, RESEARCH, invoke, issue

pytestmark = pytest.mark.db


async def test_a_token_is_accepted_until_its_expiry_and_refused_at_it(client, clock):
    token = (await issue(client, ttl_seconds=5)).json()["token"]
    clock.advance(4)
    assert (await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001"})).status_code == 200
    clock.advance(1)
    response = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001"})
    assert response.status_code == 401 and response.json()["error"]["code"] == "token_expired"


async def test_an_expired_refund_token_cannot_post_a_refund(client, clock):
    token = (await issue(client, agent=BILLING, tool="issue_refund", ttl_seconds=5)).json()["token"]
    clock.advance(10)
    response = await invoke(
        client,
        token,
        "issue_refund",
        {"customer_id": "CUS-1001", "amount_cents": 100, "reason": "late retry"},
        idem="expired-key-0001",
    )
    assert response.status_code == 401 and response.json()["error"]["code"] == "token_expired"


async def test_a_ttl_below_the_minimum_is_refused_at_issuance(client):
    response = await issue(client, ttl_seconds=2)
    assert response.status_code == 400 and response.json()["error"]["code"] == "ttl_out_of_range"


async def test_a_read_token_is_refused_by_every_other_tool(client):
    token = (await issue(client)).json()["token"]
    for tool, args in (
        ("read_customer_record", {"customer_id": "CUS-1001"}),
        ("issue_refund", {"customer_id": "CUS-1001", "amount_cents": 100, "reason": "wrong aud"}),
    ):
        response = await invoke(client, token, tool, args, idem="aud-key-0001")
        assert response.status_code == 401, tool
        assert response.json()["error"]["code"] == "wrong_audience"


async def test_a_token_with_an_unknown_algorithm_is_refused(client):
    token = (await issue(client)).json()["token"]
    header, payload, _ = token.split(".")
    alg_none = jwt.encode(
        json.loads(base64.urlsafe_b64decode(payload + "==")),
        key=None,
        algorithm="none",
        headers={"kid": json.loads(base64.urlsafe_b64decode(header + "=="))["kid"]},
    )
    response = await invoke(client, alg_none, "read_ticket", {"ticket_id": "TCK-1001"})
    assert response.status_code == 401 and response.json()["error"]["code"] == "token_invalid"


async def test_a_token_signed_by_a_rogue_key_with_the_right_kid_is_refused(client, app):
    from app.issuers.local_signing import LocalSigningIssuer

    rogue = LocalSigningIssuer()
    services = app.state.services
    claims = {
        "iss": services.settings.token_issuer,
        "sub": RESEARCH,
        "aud": "p32://tools/read_ticket",
        "iat": int(services.clock()),
        "exp": int(services.clock()) + 30,
        "jti": "forged",
        "scope": "tickets.read",
        "tenant_id": "acme-corp",
        "task_id": "task-4711",
        "tool": "read_ticket",
    }
    forged = jwt.encode(claims, key=rogue._private, algorithm="RS256", headers={"kid": services.signer.kid})
    response = await invoke(client, forged, "read_ticket", {"ticket_id": "TCK-1001"})
    assert response.status_code == 401 and response.json()["error"]["code"] == "token_invalid"


async def test_a_token_from_another_issuer_is_refused(client, app):
    services = app.state.services
    claims = {
        "iss": "https://evil.example",
        "sub": RESEARCH,
        "aud": "p32://tools/read_ticket",
        "iat": int(services.clock()),
        "exp": int(services.clock()) + 30,
        "jti": "evil",
        "scope": "tickets.read",
        "tenant_id": "acme-corp",
        "task_id": "task-4711",
        "tool": "read_ticket",
    }
    token = services.signer.sign(claims)
    response = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001"})
    assert response.status_code == 401 and response.json()["error"]["code"] == "token_invalid"
