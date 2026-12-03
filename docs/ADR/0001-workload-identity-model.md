# ADR 0001: Workload identity model

Status: accepted (fixture scope).

## Context
Agents call tools on behalf of tasks. A static API key per agent is broad and long-lived. The PRD asks for
short-lived, least-privilege tokens per agent, per task and per tool, with audience binding and expiry.

## Decision
- Each agent is a SPIFFE-style workload (`spiffe://p32.test/agent/<name>`) registered with selectors (namespace,
  service account, image) and a maximum token lifetime.
- The broker attests the workload by matching selectors before it signs anything. Unknown IDs and selector
  mismatches are refused. Mismatch responses name the keys only.
- A token is an RS256 JWT with `aud` set to exactly one tool (`p32://tools/<tool>`), exactly one scope (the tool's
  scope), a `task_id` claim, a `tenant_id` claim, a `jti`, and an `exp` no more than the lifetime policy allows.
- Requests may not widen the scope. Asking for any scope other than the tool's own is `scope_escalation`.
- The resource verifies signature, algorithm, issuer, audience, expiry and task binding on every call, in that order.

## Consequences
- A token is useful for one tool, one task and a few minutes at most.
- Adding a tool means adding an audience, a scope and a registry grant. There is no implicit access.
- The registry becomes the trust anchor and must be governed like a permission file.

## Alternatives considered
- Static API keys per agent: rejected, long-lived and not task-bound.
- One broad token per agent: rejected, it turns any leak into access to every tool.
- Opaque tokens with introspection: rejected for this slice, since it adds a call on every use. Deferred.
