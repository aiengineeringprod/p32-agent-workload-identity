"""Adversarial: a token and the API key never appear in logs, audit rows, metrics, tables or refusal bodies.

The one place a token legitimately appears is the body of the issuance response. Everything else is checked.
"""

import logging
import re

import pytest
from sqlalchemy import text

from tests.support import AUDITOR_KEY, OPERATOR_KEY, headers, invoke, issue

pytestmark = pytest.mark.db
JWT_SHAPE = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")


async def test_tokens_and_keys_stay_out_of_every_secondary_surface(client, app, caplog):
    caplog.set_level(logging.DEBUG)
    issued = (await issue(client)).json()
    token = issued["token"]
    ok = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-1001"})
    refused = await invoke(client, token, "read_ticket", {"ticket_id": "TCK-9999"})
    wrong = await invoke(
        client,
        token,
        "issue_refund",
        {"customer_id": "CUS-1001", "amount_cents": 100, "reason": "wrong audience"},
        idem="disclosure-key-0001",
    )
    assert ok.status_code == 200 and refused.status_code == 400 and wrong.status_code == 401

    surfaces = [caplog.text, ok.text, refused.text, wrong.text]
    surfaces.append((await client.get("/api/v1/audit", headers=headers(AUDITOR_KEY))).text)
    surfaces.append((await client.get("/api/v1/tokens", headers=headers(AUDITOR_KEY))).text)
    surfaces.append((await client.get("/metrics", headers=headers(AUDITOR_KEY))).text)
    engine = app.state.services.store.engine
    async with engine.connect() as conn:
        for table in ("issued_tokens", "audit_events", "idempotency_records"):
            rows = (await conn.execute(text(f"SELECT CAST(t AS TEXT) FROM {table} t"))).scalars().all()
            surfaces.extend(rows)

    for surface in surfaces:
        assert token not in surface
        assert OPERATOR_KEY not in surface
        assert not JWT_SHAPE.search(surface), "a JWT-shaped string leaked"
    fingerprint = issued["fingerprint"]
    assert any(fingerprint in s for s in surfaces[4:])


async def test_the_bearer_header_is_not_echoed_in_a_refusal(client):
    token = (await issue(client)).json()["token"]
    response = await client.post(
        "/api/v1/tools/read_ticket/invoke",
        json={"arguments": {"ticket_id": "x"}},
        headers={"Authorization": f"Bearer {token}x"},
    )
    assert token not in response.text
    assert response.status_code in (400, 401, 403)
