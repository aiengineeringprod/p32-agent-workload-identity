# ADR 0003: Token issuance is not idempotent; side effects are

Status: accepted.

## Context
Mutating endpoints should accept an `Idempotency-Key` where the PRD implies side effects. Token issuance changes
state (it records a token), but the broker never stores the token itself, by design.

## Decision
- `POST /api/v1/tokens` does not accept an idempotency key. A lost response is handled by asking for a new token.
  The old one expires within its short lifetime, and both issuances are audited.
- Side-effecting tools (`issue_refund`) require an `Idempotency-Key`. The key and a hash of the arguments are stored
  before the ledger is called. A completed key replays its result. A key whose outcome is unknown is reconciled
  against the ledger before anything is posted again. The same key with a different body is `idempotency_conflict`.

## Why not replay token issuance
Replaying a token response would require storing the bearer value, or re-deriving it. Either makes the database a
credential store, which the threat model forbids.

## Consequences
- Clients must tolerate a second valid token after a retry. This is documented in the API description.
