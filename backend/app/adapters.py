"""Chooses the identity source and token issuer from configuration. Unknown names fail at startup."""

from .config import Settings
from .identity.sources.azure_managed_identity import AzureManagedIdentitySource
from .identity.sources.spiffe_registry import SpiffeRegistrySource
from .issuers.base import TokenSigner
from .issuers.entra_workload import EntraWorkloadIssuer
from .issuers.local_signing import LocalSigningIssuer


def build_identity_source(settings: Settings):
    if settings.identity_source == "spiffe_registry":
        return SpiffeRegistrySource(settings.registry_path, settings.trust_domain)
    if settings.identity_source == "azure_managed_identity":
        return AzureManagedIdentitySource()
    raise ValueError(f"unknown IDENTITY_SOURCE {settings.identity_source!r}")


def build_token_signer(settings: Settings) -> TokenSigner:
    if settings.token_issuer_kind == "local_signing":
        return LocalSigningIssuer()
    if settings.token_issuer_kind == "entra_workload":
        return EntraWorkloadIssuer()
    raise ValueError(f"unknown TOKEN_ISSUER_KIND {settings.token_issuer_kind!r}")
