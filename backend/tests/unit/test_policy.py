from app.config import Settings
from app.identity.model import WorkloadEntry
from app.policy import evaluate

SETTINGS = Settings(database_url="postgresql+asyncpg://x", min_ttl_seconds=5, max_ttl_seconds=300)
RESEARCH = WorkloadEntry(
    spiffe_id="spiffe://p32.test/agent/research-reader",
    display_name="Research",
    tenant_id="acme-corp",
    max_ttl_seconds=120,
    selectors={},
    tool_scopes={"read_ticket": ("tickets.read",)},
)


def decide(**overrides):
    args = {
        "entry": RESEARCH,
        "caller_tenant": "acme-corp",
        "tool": "read_ticket",
        "required_scope": "tickets.read",
        "requested_scopes": [],
        "ttl_requested": 30,
        "settings": SETTINGS,
    }
    args.update(overrides)
    return evaluate(**args)


def test_allowed_request_gets_the_tool_scope_and_requested_ttl():
    decision = decide()
    assert decision.allowed and decision.code is None
    assert decision.scope == "tickets.read"
    assert decision.ttl_applied == 30


def test_ttl_is_clamped_to_the_workload_maximum():
    assert decide(ttl_requested=300).ttl_applied == 120


def test_tenant_mismatch_is_denied():
    decision = decide(caller_tenant="partner-co")
    assert not decision.allowed and decision.code == "tenant_mismatch"


def test_tool_outside_the_grant_is_denied():
    decision = decide(tool="issue_refund", required_scope="payments.refund")
    assert decision.code == "tool_not_permitted"


def test_asking_for_another_scope_is_escalation():
    assert decide(requested_scopes=["payments.refund"]).code == "scope_escalation"
    assert decide(requested_scopes=["tickets.read", "customers.read"]).code == "scope_escalation"


def test_requesting_exactly_the_tool_scope_is_allowed():
    assert decide(requested_scopes=["tickets.read"]).allowed


def test_ttl_outside_global_bounds_is_refused():
    assert decide(ttl_requested=2).code == "ttl_out_of_range"
    assert decide(ttl_requested=301).code == "ttl_out_of_range"
