# P32 threat model (STRIDE)

Scope: the broker (request, attest, issue), the resource check at each tool (use), the control-plane API, the
audit store and the UI proxy. Out of scope: the agent runtime, the tools' downstream systems beyond the fixtures,
and the identity provider in production.

Assets: the bearer tokens (short-lived credentials), the registry (who may hold which grant), the audit trail,
the idempotency records, and the payments ledger.

| Threat (STRIDE) | Example attack | Control in this project | Test |
| --- | --- | --- | --- |
| Spoofing | An unregistered workload claims an SPIFFE ID | Registry is the trust anchor; unknown IDs refused | `test_an_unregistered_spiffe_id_cannot_be_attested` |
| Spoofing | A workload presents another workload's selectors | Selectors compared key by key; mismatch refused, value not echoed | `test_a_wrong_selector_is_refused_and_the_value_is_not_echoed` |
| Spoofing | A token signed by an attacker's key with the right kid | Signature verified against the published key only | `test_a_token_signed_by_a_rogue_key_with_the_right_kid_is_refused` |
| Tampering | Editing the scope claim in a copied token | RS256 covers all claims; edit breaks the signature | `test_tampering_with_the_scope_claim_breaks_the_signature` |
| Tampering | Changing the audience to a different tool | Audience is signed; the edit breaks the signature | Covered by signature tests |
| Tampering | Forging `alg: none` or HS256 | RS256 allowlist checked before any key | `test_alg_none_is_refused_before_any_key_is_used`, `test_hs256_is_refused` |
| Repudiation | An issuance or refusal is denied later | Every issuance and denial is audited with actor, code and policy version | `test_audit_is_tenant_scoped_and_lists_issuance` |
| Information disclosure | Tokens leak into logs, spans, metrics or tables | Fingerprint only; redaction filter; no token column | `test_tokens_and_keys_stay_out_of_every_secondary_surface` |
| Information disclosure | Attestation error reveals the registry value | Only selector keys are reported | `test_a_wrong_selector_is_refused_and_the_value_is_not_echoed` |
| Information disclosure | A partner reads acme audit or records | Tenant filter on every read; other tenants see not-found | `test_audit_is_tenant_scoped_and_lists_issuance`, `test_the_partner_workload_is_bound_to_its_own_tenant_data` |
| Information disclosure | Customer contact details reach an agent | Minimised record fields | `test_customer_reads_are_minimised` |
| Denial of service | Tool hangs and holds the request | Per-attempt timeout, total deadline, bounded read retries | `test_a_persistent_read_timeout_is_a_retryable_504`, `test_the_total_deadline_caps_the_retries` |
| Denial of service | Excess token requests | Not rate limited in this fixture (see deferred controls) | Not tested; deferred |
| Elevation of privilege | Ask for a scope the tool does not need | Escalation refused before signing | `test_a_workload_cannot_ask_for_a_scope_the_tool_does_not_need` |
| Elevation of privilege | Use a read token for a refund | Audience binding | `test_a_read_token_is_refused_by_every_other_tool` |
| Elevation of privilege | Reuse a token across tasks | Task binding via X-Task-Id | `test_a_token_is_bound_to_the_task_it_was_issued_for` |
| Elevation of privilege | Replay a refund or double-post after a lost acknowledgement | Idempotency key with request hash; unknown state reconciled against the ledger | `test_an_unknown_outcome_is_reconciled_without_a_second_posting` |
| Elevation of privilege | Auditor key issues tokens | Role check on issuance | `test_auditors_cannot_issue_tokens` |

## Residual risks

- A compromised operator key can mint tokens for any registered workload in its tenant. Mitigation in production:
  operator access through Entra with conditional access, and a separate approval path for high-risk scopes.
- The fixture registry and local signing key are trust anchors for a demo only. Keys live in process memory, so a
  restart invalidates all tokens. That is intended for the fixture, not for production.
- Token theft within its lifetime is not prevented. Short lifetimes, audience binding and task binding limit the
  window and the places a token works. Sender-constrained tokens (for example mTLS or DPoP) are deferred.
- The UI proxy injects the operator key. Anyone who can reach the UI can use the operator role. This is a local
  demonstration gateway; production uses user sign-in.
- Token issuance is not idempotent by design (see ADR 0003), so a client that retries issuance creates a second valid
  token. Both expire quickly and are audited.

## Human intervention paths

Revocation of an individual token is not implemented (the jti is recorded, so a revocation list is a deferred
extension). Operators can reduce exposure by shortening the registry's `max_ttl_seconds`, removing a grant, or
rotating the signing key in production through the identity provider.
