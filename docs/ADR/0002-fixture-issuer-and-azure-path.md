# ADR 0002: Local signing and the Azure production path

Status: accepted.

## Context
The project must run offline with no paid calls, and the PRD names Azure Managed Identity as the production path.
Azure is not reachable from the build environment, so no live Azure behaviour can be claimed.

## Decision
- Fixture mode uses an RS256 key generated in process memory (`LocalSigningIssuer`). It is never written to disk, so
  every restart invalidates all tokens. The public key set is published at `/.well-known/jwks.json`.
- Fixture identity uses the SPIFFE-style registry file (`SpiffeRegistrySource`).
- The production path is documented as two adapters with the same contracts:
  `AzureManagedIdentitySource` (attestation through IMDS) and `EntraWorkloadIssuer` (signing by Entra). In fixture
  mode both refuse with `source_unavailable` or `issuer_unavailable`. They do not fall back silently.
- Adapters are chosen by configuration and unknown names fail at startup.

## Consequences
- The fixture is honest about what it is. A reviewer can see exactly which path is missing.
- Replacing the fixture with Entra changes the issuer and the verification key source, not the claim model.

## Not verified
Live IMDS requests, Entra token exchange, Entra JWKS verification, and the Bicep deployment.
