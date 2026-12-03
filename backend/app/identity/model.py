"""A registered workload. The SPIFFE ID is the stable name; selectors are the evidence an attestor checks."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class WorkloadEntry:
    spiffe_id: str
    display_name: str
    tenant_id: str
    max_ttl_seconds: int
    selectors: dict[str, str]
    # Tool name -> scopes this workload may hold for that tool. Anything else is escalation.
    tool_scopes: dict[str, tuple[str, ...]] = field(default_factory=dict)
