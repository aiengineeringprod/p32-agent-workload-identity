import type { Identity, Stage } from "./types";

/** The five lifecycle stages in the order the animation shows them. "denied" is shown only as a refusal. */
export const RAIL: Stage[] = ["requested", "attested", "issued", "used", "expired"];

export const RAIL_LABELS: Record<string, string> = {
  requested: "Request",
  attested: "Attest",
  issued: "Issue",
  used: "Use",
  expired: "Expire",
};

/** Never show a token. The header segment is public JSON; the payload and signature stay hidden. */
export function maskToken(token: string): string {
  const header = token.split(".")[0] ?? "";
  return `${header.slice(0, 12)}... [token redacted]`;
}

/** Whole seconds left until expiry, never negative. */
export function remainingSeconds(expiresAtMs: number, nowMs: number): number {
  return Math.max(0, Math.ceil((expiresAtMs - nowMs) / 1000));
}

export function isExpired(expiresAtMs: number, nowMs: number): boolean {
  return nowMs >= expiresAtMs;
}

export function formatCountdown(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  const rest = String(seconds % 60).padStart(2, "0");
  return `${minutes}:${rest}`;
}

/** Stages that have been reached, in rail order. A denied request reaches nothing past its last good stage. */
export function reachedStages(lifecycle: string[], expired: boolean): Stage[] {
  const reached = RAIL.filter((stage) => lifecycle.includes(stage) && stage !== "expired");
  return expired ? [...reached, "expired"] : reached;
}

export function toolsFor(identity: Identity | undefined): string[] {
  return identity ? Object.keys(identity.tool_scopes) : [];
}

export function scopeFor(identity: Identity | undefined, tool: string): string {
  return identity?.tool_scopes[tool]?.[0] ?? "";
}

export interface TokenRequestInput {
  identity: Identity;
  tool: string;
  task: string;
  ttl: number;
  scopes?: string[];
}

/** The body the UI sends. The selectors are the workload's own presentation, taken from the registry view. */
export function buildTokenBody(input: TokenRequestInput): Record<string, unknown> {
  return {
    agent_id: input.identity.spiffe_id,
    task_id: input.task,
    tool: input.tool,
    scopes: input.scopes ?? [],
    ttl_seconds: input.ttl,
    purpose: `Demonstration request for ${input.tool} on task ${input.task}`,
    attestation: { selectors: input.identity.selectors },
  };
}

/** A new task identifier that matches the API pattern (letters, digits, hyphen; 4 to 64 characters). */
export function newTaskId(random: () => number = Math.random): string {
  return `task-${Math.floor(random() * 9000) + 1000}`;
}

const MESSAGES: Record<string, string> = {
  unknown_identity: "The SPIFFE ID is not in the registry, so no workload can be attested.",
  attestation_failed: "The workload's selectors do not match its registry entry.",
  tenant_mismatch: "The workload belongs to another tenant than the caller.",
  tool_not_permitted: "This workload has no grant for that tool. Deny by default.",
  scope_escalation: "The workload asked for a scope the tool does not need. Refused.",
  ttl_out_of_range: "The lifetime is outside the policy bounds.",
  token_expired: "The token has expired. Its lifetime is over; request a new one for the task.",
  wrong_audience: "This token was issued for a different tool. Audience binding refused it.",
  insufficient_scope: "The token lacks the scope this tool needs.",
  task_mismatch: "The X-Task-Id header does not match the task the token is bound to.",
  token_invalid: "The token failed verification (signature, algorithm, issuer or claims).",
  dependency_timeout: "The downstream read timed out after bounded retries. Safe to retry later.",
  unknown_remote_outcome: "The refund may have been posted. Reconcile with the same Idempotency-Key.",
  idempotency_key_required: "A side-effecting tool needs an Idempotency-Key header.",
  source_unavailable: "The identity source is not available in this deployment.",
};

export function describeError(code: string): string {
  return MESSAGES[code] ?? "The request was refused. See the error code.";
}

/** The rail's CSS class for one stage, given where the token is now. */
export function nodeState(stage: Stage, reached: Stage[], current: Stage | null): "done" | "active" | "idle" {
  if (current === stage) return "active";
  return reached.includes(stage) ? "done" : "idle";
}

/** Arguments the demonstration sends for each tool. The fault field is the only way to exercise retries and unknown outcomes. */
export function defaultArguments(tool: string, fault: string = "none"): Record<string, unknown> {
  if (tool === "read_ticket") return { ticket_id: "TCK-1001", fault };
  if (tool === "read_customer_record") return { customer_id: "CUS-1001", fault };
  return { customer_id: "CUS-1001", amount_cents: 1500, reason: "duplicate charge", fault };
}

export function needsIdempotencyKey(tool: string): boolean {
  return tool === "issue_refund";
}
