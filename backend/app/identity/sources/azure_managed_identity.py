"""Production path (documented, not live): attest with Azure Managed Identity.

In Azure, a Container App or AKS workload has a user-assigned managed identity. The workload asks the Instance
Metadata Service (IMDS) for a token for a resource, and the broker maps the managed identity's client ID and
resource ID to a SPIFFE-style entry. Fixture mode has no IMDS endpoint, so this source refuses every request
with source_unavailable. See deploy/azure/README.md for the mapping and the unverified steps.
"""

from ...errors import DomainError
from ..model import WorkloadEntry


class AzureManagedIdentitySource:
    name = "azure_managed_identity"

    def identities(self) -> list[WorkloadEntry]:
        return []

    async def attest(self, agent_id: str, selectors: dict[str, str]) -> WorkloadEntry:
        raise DomainError(
            "source_unavailable",
            "Azure Managed Identity attestation needs the IMDS endpoint. Fixture mode cannot attest; "
            "set IDENTITY_SOURCE=spiffe_registry or see deploy/azure/README.md.",
        )
