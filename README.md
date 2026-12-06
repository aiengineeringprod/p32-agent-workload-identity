# P32: Agent Workload Identity

Short-lived, least-privilege tokens for AI agents: one per agent, per task and per tool, bound to an audience and
expiring in seconds. This is a fixture-mode learning project. Live Azure was not verified (see
[docs/verification.md](docs/verification.md)).

## Run with Docker Compose (primary path)

```bash
cp .env.example .env
# Replace the three values in .env with: openssl rand -hex 32
docker compose up --build -d
```

- UI: http://127.0.0.1:5232
- API docs (Swagger): http://127.0.0.1:8232/docs
- Readiness: http://127.0.0.1:8232/health/ready
- Jaeger (traces): http://127.0.0.1:16732

**Verification status:** current fixture container evidence and its limits are in
[docs/verification.md](docs/verification.md). The earlier native run is retained as historical evidence.

Stop with `docker compose down`. The `.env` file holds local secrets; it is git-ignored and must not be committed.

## Screenshots

| Token lifecycle, rail at Use | Token issued (masked) |
| --- | --- |
| ![Token lifecycle, token used](docs/screenshots/token-lifecycle-used.png) | ![Token issued](docs/screenshots/token-lifecycle-issued.png) |
| ![Escalation refused](docs/screenshots/token-lifecycle-escalation-refused.png) | ![Lifecycle at start](docs/screenshots/token-lifecycle-initial.png) |
| ![Identities and scopes](docs/screenshots/identities-scopes.png) | ![Tokens and audit](docs/screenshots/tokens-audit.png) |
| ![About this project](docs/screenshots/about-project.png) | ![Code explained](docs/screenshots/code-explained.png) |
| ![Check my understanding](docs/screenshots/check-my-understanding.png) | |

## What it does

An agent is a SPIFFE-style workload, for example `spiffe://p32.test/agent/research-reader`. The lifecycle has five
stages:

1. **Request.** An operator asks for a token for one agent, one task and one tool.
2. **Attest.** The workload's selectors (namespace, service account, image) are matched with its registry entry.
3. **Issue.** The policy is evaluated (tenant, tool grant, scope escalation, lifetime). An RS256 token is signed with
   `aud` set to that tool, one scope, the task, and an expiry that is clamped to the workload's maximum. It is returned once.
4. **Use.** The tool verifies the signature, issuer, audience, expiry, scope and task binding before it runs.
5. **Expire.** After `exp` every use is refused with `token_expired`.

Denials are typed and audited: `unknown_identity`, `attestation_failed`, `tenant_mismatch`, `tool_not_permitted`,
`scope_escalation`, `wrong_audience`, `task_mismatch`, `token_expired`, `dependency_timeout`, `unknown_remote_outcome`.

Three tools demonstrate the rules: `read_ticket` (tickets.read), `read_customer_record` (customers.read, minimised
output) and `issue_refund` (payments.refund, requires `Idempotency-Key`, reconciles unknown outcomes).

## API in brief

```bash
# Operator key (X-API-Key) asks for a token. The UI does this through its server-side proxy.
curl -s -X POST http://127.0.0.1:8232/api/v1/tokens \
  -H "X-API-Key: $P32_API_KEY" -H "Content-Type: application/json" \
  -d '{"agent_id":"spiffe://p32.test/agent/research-reader","task_id":"task-4711","tool":"read_ticket",
       "ttl_seconds":30,"purpose":"Summarise one ticket",
       "attestation":{"selectors":{"k8s:namespace":"agents","k8s:service_account":"research-reader","image":"research-reader:1.4"}}}'

# Bearer token, bound to that tool and task
curl -s -X POST http://127.0.0.1:8232/api/v1/tools/read_ticket/invoke \
  -H "Authorization: Bearer $TOKEN" -H "X-Task-Id: task-4711" -H "Content-Type: application/json" \
  -d '{"arguments":{"ticket_id":"TCK-1001"}}'
```

Errors use the envelope `{"error":{"code","message","retryable"},"request_id"}`. The full contract is in
[api/openapi.json](api/openapi.json) and at `/docs`.

## Architecture

See [docs/architecture.md](docs/architecture.md) for the components, module map, data model and failure table, and
[docs/ADR](docs/ADR) for the decisions. The threat model is in [security/threat-model.md](security/threat-model.md).

## Local run without Docker

Requirements: Python 3.11+, Node 22, PostgreSQL 16 (any local cluster works).

```bash
# Database
createdb p32 && createdb p32_test

# API (from backend/)
python3 -m venv .venv && . .venv/bin/activate && pip install -e '.[test]'
export DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:5432/p32
export AUTH_KEYS='{"<operator key>":{"tenant_id":"acme-corp","caller":"acme-platform","role":"operator"}}'
export FAULT_INJECTION=true
uvicorn app.main:app --host 127.0.0.1 --port 8232

# UI (from frontend/)
npm install
P32_API_KEY=<operator key> npm run dev -- --port 5232   # Vite proxies /api and adds the key server-side
```

## Tests

```bash
# Backend: unit, integration (database) and adversarial. Set TEST_DATABASE_URL to a database whose name contains p32_test.
cd backend && TEST_DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:5432/p32_test python -m pytest -q

# Frontend: type check, unit tests, build, end-to-end
cd frontend && npm run typecheck && npm test && npm run build && npm run test:e2e

# Scenario replay and latency (API running on 8232)
P32_API_KEY=<operator key> python3 eval/benchmark.py http://127.0.0.1:8232 eval/results.json 200
```

Each acceptance criterion and adversarial case is mapped to its test in [docs/verification.md](docs/verification.md).

## Security notes

- Tokens are shown once in the issuance response. They are never stored, logged, traced or placed in metrics. The
  broker keeps a 12-digit fingerprint and the claims. Tests check every surface.
- RS256 only. `none` and HS256 are refused before any key is chosen. The signing key lives in process memory.
- Scope is never widened. A tool needs one scope, and any other request is `scope_escalation`.
- The browser never receives the operator key. nginx (and the Vite dev proxy) adds it server-side. This is a local
  demonstration gateway; production uses user sign-in.
- Customer reads omit contact details. Cross-tenant reads report not-found.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `source_unavailable` on token request | `IDENTITY_SOURCE=azure_managed_identity` is set. Fixture mode needs `spiffe_registry`. |
| `invalid_api_key` in the UI | `P32_API_KEY` in `.env` does not match the API's `AUTH_KEYS`. Recreate the stack after editing. |
| `token_expired` after a short wait | The token's lifetime (`ttl_seconds`, minimum 5) has passed. Request a new token for the task. |
| `request_in_progress` on a refund | Another request with the same `Idempotency-Key` is running. Wait and retry with the same key and body. |
| `unknown_remote_outcome` | The ledger did not acknowledge. Retry with the same key and body to reconcile. Do not change the body. |
| `fault_injection_disabled` | Fault names need `FAULT_INJECTION=true`, which is on in Compose and in the fixture. |
| Tests skipped | `TEST_DATABASE_URL` is not set, so DB tests are skipped. Unit tests still run. |
| Vitest fails in a path containing `:` | Run Vitest from a copy of the frontend in a path without a colon. |

## Known limitations and deferred controls

- Fixture only: the registry and the signing key are not production trust anchors. Azure Managed Identity and Entra
  issuance are documented (`deploy/azure/README.md`) but not live; the Bicep template is unvalidated.
- No token revocation list (the `jti` is recorded, so this is a straightforward extension).
- No rate limiting on the token endpoint, no sender-constrained tokens (mTLS or DPoP), no key rotation.
- Token issuance is not idempotent by design (ADR 0003).
- Not an MCP server. The tools are plain HTTP; MCP binding is out of scope for this slice.
- Benchmarks are a single-client sequential run on loopback. No concurrency or load test was run.
- Current fixture Compose/image evidence is recorded in [docs/verification.md](docs/verification.md). Jaeger trace contents, clean-checkout reproduction and hosted CI remain unverified.

## Project layout

```text
backend/        FastAPI app, identity sources, issuers, verifier, tools, tests (unit, integration, adversarial)
frontend/       React, Vite and TypeScript UI, Vitest tests, Playwright e2e and screenshot script
fixtures/       scenarios.json, the replayable scenario set used by eval/benchmark.py
eval/           benchmark.py and results.json
api/            openapi.json exported from the running API
deploy/         init.sql and the Azure Bicep template (production path, unverified)
docs/           architecture, verification, ADRs and screenshots
security/       threat model (STRIDE)
observability/  Prometheus queries for the emitted metrics
```

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
This project also runs Playwright scenarios; install frontend dependencies and Chromium before running locally.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p32 --browser
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
