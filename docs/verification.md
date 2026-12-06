# P32 verification

## Current fixture container release (2026-12-06)

The isolated Compose runner passed configuration, image builds, service readiness,
HTTP/OpenAPI/Swagger smoke checks, **80 backend, 21 frontend and 5 browser tests**,
with no skipped tests and successful owned-stack cleanup. Nine working captures
are refreshed in `docs/screenshots/` and linked from the README. The mandatory
screenshot hook issues and uses a bound token, requires an actual HTTP 403
`scope_escalation` attempt receipt, loads broker source and grades at least seven
questions. Browser scenarios also check quiz reset and live token API documentation.
The initial failed screenshot assertion and redacted logs are retained.

Evidence: [`results.json`](../../../quality/ci-checks/p32-browser-release/results.json).
Repeat from the project root:

```bash
python3 .github/scripts/compose_ci.py --project-id p32 --browser
```

This is source-fingerprinted fixture worktree evidence using temporary credentials
and databases, a local signing key and a SPIFFE-style registry. It does not verify
a live SPIRE/Entra identity provider, Azure deployment, hosted Actions, clean-checkout
reproduction, collector delivery or independent acceptance. Existing databases
were preserved.

## Historical native verification

This page maps each PRD acceptance criterion and each adversarial requirement to the test that checks it, and says
what was run, what passed, and what was not verified.

## Environment of this build

- Native run: Python 3.11 venv, uvicorn with one worker on 127.0.0.1:8232, PostgreSQL 17 (Homebrew) on 127.0.0.1:55456
  (databases `p32` and `p32_test`). Compose uses PostgreSQL 16, so the database version differs from Compose.
- Frontend: Node 26, Vite 7, Vitest 5, Playwright 1.65 with its Chromium. The UI ran on 127.0.0.1:5232 through
  `vite preview`, which proxies `/api` and adds the operator key server-side.
- Docker: `timeout 15 docker info` did not respond. The Docker engine was **not** restarted. `docker compose config`,
  `docker compose up --build -d` and the `/health/ready` check through Compose were **not run**.
- Vitest runs from a colon-free mirror (the workspace path contains a colon, which breaks Vitest's jsdom suites). The
  mirror is a copy of the frontend in the project's scratchpad folder. Type check, build and Playwright ran in the workspace.

## Results

| Check | Command or method | Result |
| --- | --- | --- |
| Backend lint | `ruff check app tests` | Clean |
| Backend tests | `pytest tests` with `TEST_DATABASE_URL` naming `p32_test` | **80 passed, 0 failed** (45 unit, 16 integration, 19 adversarial) |
| Type check | `tsc --noEmit` | Pass |
| Frontend unit tests | `vitest run` (from the colon-free mirror) | **21 passed, 0 failed** (3 files) |
| Production build | `npm run build` | Pass (1587 modules) |
| End-to-end | Playwright `test`, 5 specs | **5 passed, 0 failed** |
| OpenAPI export | `GET /openapi.json` to `api/openapi.json` | 10 paths, every operation has a summary |
| Scenario replay | `eval/benchmark.py`, `fixtures/scenarios.json` | **12 of 12** passed, on two consecutive runs |
| Screenshots | `frontend/scripts/screenshots.mjs` (Playwright, `node`) | **9 captured** in `docs/screenshots/` |
| Docker Compose | `docker compose config` / `up` | **Not run** (Docker did not respond) |

### Latency (this environment only)

From `eval/results.json`, 200 sequential iterations, concurrency 1, fixture mode, loopback:

| Operation | p50 | p95 | p99 |
| --- | --- | --- | --- |
| Issue token (request, attest, issue) | 4.5 ms | 6.8 ms | 10.7 ms |
| Invoke read_ticket (verify, scope, task, read) | 4.0 ms | 6.8 ms | 8.6 ms |

About 110 issue-and-read pairs per second on one client. These are not production or cloud numbers, and no
concurrency or load test was run.

## Acceptance criteria (PRD section 12)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Setup and execution from a clean checkout with documented commands | README commands for Compose and native runs. Native backend, frontend install, build, tests and screenshots were all run. | Native: verified. Compose: **not run**. |
| API contracts and configuration are versioned | `api/openapi.json`; `CONTRACT_VERSION` and `POLICY_VERSION` in `config.py`; policy version written to every audit row. `test_openapi_documents_every_operation_with_a_summary`, `test_token_request_refuses_unknown_fields_and_bad_ids` | Verified |
| At least 10 positive, negative and boundary cases | 80 backend tests, including boundary cases `test_expiry_is_exact`, `test_expiry_is_exact_at_the_boundary`, `test_ttl_is_clamped_to_the_workload_maximum`, `test_ttl_outside_global_bounds_is_refused`, `test_requesting_exactly_the_tool_scope_is_allowed`; and 12 replayed scenarios | Verified |
| Authorization and tenant isolation tests pass | `test_identities_are_limited_to_the_callers_tenant`, `test_audit_is_tenant_scoped_and_lists_issuance`, `test_a_partner_key_cannot_mint_a_token_for_an_acme_workload`, `test_tenant_mismatch_is_denied`, `test_the_partner_workload_is_bound_to_its_own_tenant_data`, `test_directory_hides_other_tenants_and_minimises_fields`, `test_auditors_cannot_issue_tokens`, `test_roles_are_ordered_and_an_auditor_cannot_operate` | Verified |
| Timeout, retry and unknown-outcome behaviour demonstrated | `test_a_transient_read_timeout_is_retried_within_the_deadline` (200, attempts 2); `test_a_persistent_read_timeout_is_a_retryable_504` (504, retryable); `test_an_unknown_outcome_is_reconciled_without_a_second_posting` (502, then replay, one posting); `test_a_refund_replays_for_the_same_key_and_conflicts_for_a_different_body`; `test_the_total_deadline_caps_the_retries`; scenarios S09, S10, S11 | Verified |
| Traces and operational metrics are queryable | `/metrics` exposes `p32_*` counters and the histogram (`test_operations_and_knowledge_routes`). PromQL in `observability/queries.promql`. Spans are created in-process with OpenTelemetry. | Metrics: verified. Traces in Jaeger: **not verified** (Compose not run). |
| README covers architecture, local run, tests, security, troubleshooting | `README.md`, `docs/architecture.md`, `security/threat-model.md` | Written; the Compose path is unverified |
| Known limitations and deferred production controls are documented | README "Known limitations", `security/threat-model.md` residual risks, ADR 0002 "Not verified" | Documented |

## Adversarial requirements

| Requirement | Tests |
| --- | --- |
| **Expiry** | `test_a_token_is_accepted_until_its_expiry_and_refused_at_it` (accepted at +4 s, refused at +5 s with `token_expired`); `test_an_expired_refund_token_cannot_post_a_refund`; `test_expiry_is_exact` (unit, verifier boundary); `test_expired_and_denied_are_terminal` and `test_expiry_is_exact_at_the_boundary` (lifecycle); scenario S12 (real 5.5 s wait, then `token_expired`) |
| **Audience mismatch** | `test_a_read_token_is_refused_by_every_other_tool` (401 `wrong_audience` on two other tools); `test_wrong_audience_is_refused_with_its_own_code` (unit); `test_a_token_from_another_issuer_is_refused`; scenario S05 |
| **Scope escalation attempts** | `test_a_workload_cannot_ask_for_a_scope_the_tool_does_not_need` (403 `scope_escalation`, two variants); `test_asking_for_another_scope_is_escalation` (unit); `test_a_workload_cannot_obtain_a_tool_outside_its_grant`; `test_tampering_with_the_scope_claim_breaks_the_signature`; `test_a_validly_signed_token_without_the_tool_scope_is_insufficient`; scenarios S03, S04 |
| **Token non-disclosure in logs and elsewhere** | `test_tokens_and_keys_stay_out_of_every_secondary_surface` checks the captured log, refusal bodies, audit rows, the token and tables, the metrics output, and the operator key, with a JWT-shape scan; `test_the_bearer_header_is_not_echoed_in_a_refusal`; `test_jwt_and_bearer_values_are_masked_in_text`, `test_log_filter_scrubs_the_rendered_message`, `test_secret_named_fields_are_masked_recursively`, `test_fingerprint_is_short_and_does_not_contain_the_token` (unit) |

Other adversarial cases covered: `alg: none` and HS256 (`test_alg_none_is_refused_before_any_key_is_used`,
`test_hs256_is_refused`); a rogue key with the right `kid` (`test_a_token_signed_by_a_rogue_key_with_the_right_kid_is_refused`,
`test_signature_from_another_key_is_refused`); task reuse (`test_a_token_is_bound_to_the_task_it_was_issued_for`,
scenario S06); unregistered identity (`test_an_unregistered_spiffe_id_cannot_be_attested`); selector mismatch without
value disclosure (`test_a_wrong_selector_is_refused_and_the_value_is_not_echoed`); unknown key (`test_an_unknown_key_is_refused`);
Azure path refusal (`test_the_azure_identity_path_refuses_in_fixture_mode`); fault names refused when injection is off
(`test_fault_names_are_refused_when_injection_is_off`).

## Frontend checks

- `knowledge-data.test.ts`: at least four quiz tracks, seven questions each, valid answer indices, unique options,
  explanations; the glossary and tools entries.
- `Quiz.test.tsx`: grading stays disabled until every answer is chosen, scoring, changing track clears the score,
  wrong answers earn nothing, and reset.
- `lifecycle-logic.test.ts`: token masking, countdown and exact expiry, rail states, request body construction, error
  messages.
- `project.spec.ts` (Playwright): the lifecycle issues, uses and refuses an escalation; the Knowledge Base order and the
  quiz at the bottom; Code Explained shows the allowlisted module; the quiz grades and resets; API Explorer lists operations.

## Not verified

- Docker Compose: `docker compose config`, `up --build`, the `/health/ready` check through Compose, and nginx rendering
  of the template inside a container. The Docker engine did not respond.
- Backend and frontend container images (`docker build`).
- Postgres 16 specifically (native verification used PostgreSQL 17).
- Jaeger receipt of OTLP spans.
- Live Azure: Managed Identity IMDS attestation, Entra token issuance and JWKS verification, and `az bicep build` or
  deployment of `deploy/azure/main.bicep`.
- Load or concurrency behaviour beyond a single sequential client; rate limiting is not implemented.
- Token revocation, sender-constrained tokens and key rotation (deferred, see README).
- MCP binding (not part of this slice).
