# Azure deployment (production path, not verified)

This folder describes how the P32 broker would run on Azure. Nothing here was deployed, and `main.bicep` was not
compiled with `az bicep build` in this build, because Azure is not reachable from the build environment.

## Identity mapping

| Fixture (this project) | Azure production path |
| --- | --- |
| `IDENTITY_SOURCE=spiffe_registry` with selectors in `fixtures/registry.json` | `IDENTITY_SOURCE=azure_managed_identity`. The workload asks IMDS for a token for the broker resource; the broker maps the managed identity's client ID and resource ID to a registry entry. Implemented as a refusing stub in `backend/app/identity/sources/azure_managed_identity.py`. |
| `TOKEN_ISSUER_KIND=local_signing`: RS256 key in memory | `TOKEN_ISSUER_KIND=entra_workload`: Microsoft Entra signs the tokens. Verifiers fetch the tenant JWKS. Stub in `backend/app/issuers/entra_workload.py`. |
| `AUTH_KEYS` operator key | Entra sign-in for operators, or no operator path at all. |
| Fixture ledger and customer store | Your payments and CRM systems, each behind its own managed identity and audience. |

## Steps a platform team would take

1. Create the resource group and run `az deployment group validate` with `main.bicep` (not yet run).
2. Build and push both images from `backend/Dockerfile` and `frontend/Dockerfile`.
3. Give the broker identity `Microsoft.DBforPostgreSQL` access through Entra authentication, instead of the admin login
   used in the template as a placeholder.
4. Register each tool as an Entra resource (for example `api://p32-read-ticket`) and set its audience to match
   `AUDIENCE_PREFIX`. Audience values in the template are placeholders.
5. Restrict the API to internal ingress (it is) and put the UI behind an identity-aware front door.
6. Add private endpoints for PostgreSQL and remove the public network setting.

## What is not claimed

No live Azure call, token exchange, IMDS request or Entra signature was exercised. The template has placeholder
audiences and a placeholder issuer URL. Treat it as a reviewed starting point for a design review.
