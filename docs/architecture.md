# P32 architecture

## Components

```
            X-API-Key (operator)                         Bearer token (one tool audience)
 UI (nginx) ───────────────► API /api/v1/tokens ──┐     ┌──────────────── API /api/v1/tools/{tool}/invoke
 (injects key)               │                    │     │
                             ▼                    ▼     ▼
                 ┌──────────────────────────────────────────┐
                 │ TokenBroker: request → attest → issue    │──► audit_events, issued_tokens (no tokens)
                 │   policy.evaluate (deterministic)         │
                 └───────┬──────────────────────┬───────────┘
                         │ attest               │ sign (RS256)
                         ▼                      ▼
              identity/sources/*          issuers/*
              spiffe_registry (fixture)   local_signing (fixture)
              azure_managed_identity      entra_workload
              (documented, refuses)       (documented, refuses)

                 ┌──────────────────────────────────────────┐
                 │ TokenVerifier + invocation (use)         │──► tools: read_ticket, read_customer_record,
                 │   alg, kid, signature, iss, aud, exp,    │            issue_refund ──► downstream fixtures
                 │   scope, task binding, deadline          │            (tenant directory, payments ledger)
                 └──────────────────────────────────────────┘
```

## Module map

| Concern | Module |
| --- | --- |
| Lifecycle state machine | `app/lifecycle.py` |
| Issuance flow and denials | `app/broker.py` |
| Issuance rules | `app/policy.py` |
| Identity sources | `app/identity/sources/spiffe_registry.py`, `azure_managed_identity.py` |
| Token issuers | `app/issuers/local_signing.py`, `entra_workload.py` |
| Bearer verification | `app/resource/verifier.py` |
| Tool invocation | `app/resource/invocation.py` |
| Tools (one per file) | `app/tools/read_ticket.py`, `read_customer_record.py`, `issue_refund.py` |
| Retries, deadlines, faults | `app/downstream/resilience.py`, `payments.py`, `tenant_directory.py` |
| Persistence | `app/db.py`, `app/schema.sql` |
| Control-plane auth | `app/auth.py` |
| Redaction | `app/redaction.py` |

## Request flows

**Issue.** The operator's key resolves to a tenant and a role. The broker records `requested`, attests the workload
(`attested`), evaluates the policy, signs the claims (`issued`), stores the jti, fingerprint and claims, audits the
decision, and returns the token once with the lifecycle steps.

**Use.** The bearer token is verified for the tool's audience. Scope and `X-Task-Id` are checked. The tool validates
its arguments and runs under a total deadline. Reads retry within that deadline. Refunds require a key. The
invocation is audited with the outcome, and `use_count` is incremented.

**Expire.** Expiry is exact and checked at every use. A refused use after `exp` returns `token_expired` and is not
counted as a successful use.

## Data

- `issued_tokens`: jti, subject, tenant, tool, audience, scopes, task, issued and expiry times, fingerprint, uses.
- `audit_events`: request id, tenant, actor, action, resource, decision, code, policy version, redacted detail.
- `idempotency_records`: tenant, key, tool, request hash, state (`in_progress`, `completed`, `unknown`), response.

No table has a token column. The fingerprint is the first 12 hex digits of a SHA-256 over the token.

## Failure semantics

| Situation | Result |
| --- | --- |
| Unknown SPIFFE ID | 403 `unknown_identity` |
| Selector mismatch | 401 `attestation_failed` (keys only) |
| Other tenant's workload | 403 `tenant_mismatch` |
| Asking for another scope | 403 `scope_escalation` |
| Tool not in the grant | 403 `tool_not_permitted` |
| Token for another tool | 401 `wrong_audience` |
| Expired | 401 `token_expired` |
| Different task | 403 `task_mismatch` |
| Read timeout, then retry succeeds | 200, `attempts: 2` |
| Read timeout on every attempt | 504 `dependency_timeout`, retryable |
| Refund acknowledgement lost | 502 `unknown_remote_outcome`, reconcile with the same key |

## Scaling and state

The API is stateless apart from the database. Signing keys are per process in fixture mode, so multi-replica
deployments need a shared key source (the Entra path). Rate limiting is not implemented and is listed as deferred.
