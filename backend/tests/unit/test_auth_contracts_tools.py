import json

import pytest
from pydantic import ValidationError

from app.auth import authenticate, require_role
from app.config import FIXTURE_DIR
from app.contracts import TokenRequest
from app.downstream.tenant_directory import TenantDirectory
from app.errors import TAXONOMY, DomainError
from app.tools import TOOLS
from app.tools.issue_refund import IssueRefundArgs
from tests.support import AUDITOR_KEY, AUTH_KEYS, OPERATOR_KEY, FakeClock  # noqa: F401


def test_a_missing_key_is_authentication_required():
    with pytest.raises(DomainError) as info:
        authenticate(AUTH_KEYS, None)
    assert info.value.code == "authentication_required"


def test_an_unknown_key_is_refused():
    with pytest.raises(DomainError) as info:
        authenticate(AUTH_KEYS, "guessed")
    assert info.value.code == "invalid_api_key"


def test_roles_are_ordered_and_an_auditor_cannot_operate():
    operator = authenticate(AUTH_KEYS, OPERATOR_KEY)
    auditor = authenticate(AUTH_KEYS, AUDITOR_KEY)
    require_role(operator, "auditor")
    with pytest.raises(DomainError) as info:
        require_role(auditor, "operator")
    assert info.value.code == "role_forbidden"


def test_token_request_refuses_unknown_fields_and_bad_ids():
    base = {
        "agent_id": "spiffe://p32.test/agent/x",
        "task_id": "task-1",
        "tool": "read_ticket",
        "purpose": "Reading one ticket",
        "attestation": {"selectors": {}},
    }
    TokenRequest(**base)
    with pytest.raises(ValidationError):
        TokenRequest(**base, tenant_id="other")
    with pytest.raises(ValidationError):
        TokenRequest(**(base | {"agent_id": "not-a-spiffe-id"}))
    with pytest.raises(ValidationError):
        TokenRequest(**(base | {"ttl_seconds": 0}))
    with pytest.raises(ValidationError):
        TokenRequest(**(base | {"scopes": ["Bad Scope"]}))


def test_the_tool_catalogue_has_unique_audiences_one_scope_each_and_a_refund_needs_a_key():
    assert len({t.spec.name for t in TOOLS.values()}) == len(TOOLS) == 3
    assert TOOLS["issue_refund"].spec.requires_idempotency_key
    assert TOOLS["issue_refund"].spec.side_effect
    assert not TOOLS["read_ticket"].spec.side_effect
    assert TOOLS["issue_refund"].spec.required_scope == "payments.refund"


def test_tool_arguments_refuse_extra_fields_and_out_of_range_amounts():
    with pytest.raises(ValidationError):
        IssueRefundArgs(customer_id="CUS-1001", amount_cents=100, reason="duplicate charge", extra=1)
    with pytest.raises(ValidationError):
        IssueRefundArgs(customer_id="CUS-1001", amount_cents=60_000, reason="duplicate charge")


async def test_directory_hides_other_tenants_and_minimises_fields():
    directory = TenantDirectory(json.loads((FIXTURE_DIR / "tenant_data.json").read_text()))
    record = await directory.read_customer("acme-corp", "CUS-1001", "none", 1)
    assert set(record) == {"customer_id", "name", "plan", "status"}
    with pytest.raises(DomainError):
        await directory.read_customer("partner-co", "CUS-1001", "none", 1)


def test_the_taxonomy_has_the_categories_the_prd_requires():
    categories = {category for _, _, category in TAXONOMY.values()}
    assert {
        "validation",
        "authentication",
        "authorization",
        "conflict",
        "dependency_timeout",
        "unknown_outcome",
        "internal",
    } <= categories
