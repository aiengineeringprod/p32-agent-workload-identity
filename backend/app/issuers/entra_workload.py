"""Production path (documented, not live): tokens from Microsoft Entra ID for a managed identity.

The broker would request a token for each audience through the workload's managed identity and let Entra sign
it. Verifiers then fetch Entra's JWKS. Nothing is signed locally in that mode. Fixture mode refuses to sign.
"""

from typing import Any

from ..errors import DomainError


class EntraWorkloadIssuer:
    name = "entra_workload"
    kid = "entra-managed-identity"

    def sign(self, claims: dict[str, Any]) -> str:
        raise DomainError("issuer_unavailable", "Entra token issuance is not available in fixture mode.")

    def public_key(self) -> Any:
        raise DomainError("issuer_unavailable", "Entra signing keys are fetched from the tenant JWKS in production.")

    def jwks(self) -> dict[str, Any]:
        return {"keys": []}
