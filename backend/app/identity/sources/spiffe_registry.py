"""Fixture identity source: a SPIFFE-style registry file. Attestation matches the workload's selectors.

The real attestor is a SPIRE agent or the Kubernetes node. Here the registry is the trust anchor, and the
selectors in the request are compared with the entry. Only selector keys are reported on a mismatch, never values.
"""

import json
from pathlib import Path

from ...errors import DomainError
from ..model import WorkloadEntry


class SpiffeRegistrySource:
    name = "spiffe_registry"

    def __init__(self, path: Path, trust_domain: str):
        raw = json.loads(Path(path).read_text())
        if raw.get("trust_domain") != trust_domain:
            raise ValueError("registry trust domain does not match TRUST_DOMAIN")
        self._entries: dict[str, WorkloadEntry] = {}
        for item in raw["entries"]:
            if not item["spiffe_id"].startswith(f"spiffe://{trust_domain}/"):
                raise ValueError(f"{item['spiffe_id']} is outside trust domain {trust_domain}")
            entry = WorkloadEntry(
                spiffe_id=item["spiffe_id"],
                display_name=item["display_name"],
                tenant_id=item["tenant_id"],
                max_ttl_seconds=int(item["max_ttl_seconds"]),
                selectors=dict(item["selectors"]),
                tool_scopes={tool: tuple(scopes) for tool, scopes in item["tool_scopes"].items()},
            )
            self._entries[entry.spiffe_id] = entry

    def identities(self) -> list[WorkloadEntry]:
        return list(self._entries.values())

    async def attest(self, agent_id: str, selectors: dict[str, str]) -> WorkloadEntry:
        entry = self._entries.get(agent_id)
        if entry is None:
            raise DomainError("unknown_identity", "The SPIFFE ID is not registered in this trust domain.")
        missing = sorted(key for key, value in entry.selectors.items() if selectors.get(key) != value)
        if missing:
            raise DomainError(
                "attestation_failed",
                "Workload selectors do not match the registry entry.",
                {"mismatched_selector_keys": missing},
            )
        return entry
