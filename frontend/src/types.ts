export type Stage = "requested" | "attested" | "issued" | "used" | "expired" | "denied";

export interface ApiErrorBody {
  error: { code: string; message: string; retryable: boolean };
  request_id: string;
}

export interface Identity {
  spiffe_id: string;
  display_name: string;
  tenant_id: string;
  max_ttl_seconds: number;
  selectors: Record<string, string>;
  tool_scopes: Record<string, string[]>;
}

export interface ToolInfo {
  name: string;
  audience: string;
  required_scope: string;
  side_effect: boolean;
  requires_idempotency_key: boolean;
  description: string;
}

export interface LifecycleStep {
  stage: Stage;
  at: string;
  detail: string;
}

export interface TokenClaims {
  jti: string;
  sub: string;
  iss: string;
  aud: string;
  scope: string[];
  tenant_id: string;
  task_id: string;
  tool: string;
  iat: number;
  exp: number;
}

export interface TokenIssued {
  token: string;
  token_type: "Bearer";
  expires_at: string;
  ttl_applied: number;
  fingerprint: string;
  claims: TokenClaims;
  lifecycle: LifecycleStep[];
}

export interface InvokeResult {
  tool: string;
  outcome: "succeeded" | "replayed";
  result: Record<string, unknown>;
  attempts: number;
  jti: string;
  task_id: string;
  request_id: string;
}

export interface IssuedToken {
  jti: string;
  subject: string;
  tenant_id: string;
  tool: string;
  audience: string;
  scopes: string[];
  task_id: string;
  issued_at: string;
  expires_at: string;
  status: "active" | "expired";
  fingerprint: string;
  use_count: number;
  last_used_at: string | null;
}

export interface AuditEvent {
  id: number;
  request_id: string;
  tenant_id: string;
  actor: string;
  action: string;
  resource: string;
  decision: "allow" | "deny" | "info";
  code: string;
  policy_version: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface Attempt {
  label: string;
  outcome: "accepted" | "refused";
  code: string;
  status: number;
}

export interface CodeModuleView {
  module: string;
  path: string;
  source: string;
}
export type ApiError = ApiErrorBody;
