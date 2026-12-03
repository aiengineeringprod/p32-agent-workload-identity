"""Deterministic issuance policy. No model is consulted; every rule is a plain check that a test can pin down.

Order: tenant, tool permitted, scope escalation, lifetime. The first failing rule decides, and the code is the
stable taxonomy value. The policy version is written to every audit event.
"""

from dataclasses import dataclass

from .config import Settings
from .identity.model import WorkloadEntry


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    code: str | None
    message: str
    scope: str
    ttl_applied: int


def evaluate(
    entry: WorkloadEntry,
    caller_tenant: str,
    tool: str,
    required_scope: str,
    requested_scopes: list[str],
    ttl_requested: int,
    settings: Settings,
) -> PolicyDecision:
    def deny(code: str, message: str) -> PolicyDecision:
        return PolicyDecision(False, code, message, required_scope, 0)

    if entry.tenant_id != caller_tenant:
        return deny("tenant_mismatch", "The workload belongs to a different tenant than the caller.")
    if tool not in entry.tool_scopes or required_scope not in entry.tool_scopes[tool]:
        return deny("tool_not_permitted", "This workload has no grant for that tool.")
    # A tool needs exactly one scope. Asking for any other scope, even one the workload holds elsewhere, is escalation.
    if requested_scopes and set(requested_scopes) != {required_scope}:
        return deny("scope_escalation", f"The tool {tool} needs {required_scope} only.")
    if not settings.min_ttl_seconds <= ttl_requested <= settings.max_ttl_seconds:
        return deny(
            "ttl_out_of_range",
            f"ttl_seconds must be between {settings.min_ttl_seconds} and {settings.max_ttl_seconds}.",
        )
    ttl = min(ttl_requested, entry.max_ttl_seconds)
    if ttl < settings.min_ttl_seconds:
        return deny("ttl_out_of_range", "The workload's maximum lifetime is below the minimum token lifetime.")
    return PolicyDecision(True, None, "allowed", required_scope, ttl)
