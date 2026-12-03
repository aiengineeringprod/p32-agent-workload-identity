"""Versioned request and response contracts. Every model forbids unknown fields, so typos fail loudly."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Strict = ConfigDict(extra="forbid")
SPIFFE_PATTERN = r"^spiffe://[a-z0-9.-]+/[A-Za-z0-9_./-]{1,160}$"
SCOPE_PATTERN = r"^[a-z_]+\.[a-z_]+$"
TASK_PATTERN = r"^[A-Za-z0-9_-]{4,64}$"


class Attestation(BaseModel):
    """Workload evidence. In fixture mode these are selectors matched against the registry entry."""

    model_config = Strict
    selectors: dict[str, str] = Field(default_factory=dict, max_length=16)


class TokenRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "agent_id": "spiffe://p32.test/agent/research-reader",
                    "task_id": "task-4711",
                    "tool": "read_ticket",
                    "scopes": [],
                    "ttl_seconds": 30,
                    "purpose": "Summarise open ticket TCK-1001 for the support lead",
                    "attestation": {
                        "selectors": {
                            "k8s:namespace": "agents",
                            "k8s:service_account": "research-reader",
                            "image": "research-reader:1.4",
                        }
                    },
                }
            ]
        },
    )
    agent_id: str = Field(pattern=SPIFFE_PATTERN, description="SPIFFE ID of the agent workload.")
    task_id: str = Field(pattern=TASK_PATTERN, description="The task this token is bound to.")
    tool: str = Field(min_length=3, max_length=64, description="Tool the token is for (one audience per tool).")
    scopes: list[Annotated[str, StringConstraints(pattern=SCOPE_PATTERN)]] = Field(
        default_factory=list, max_length=4, description="Empty means the tool's scope."
    )
    ttl_seconds: int = Field(default=30, ge=1, le=3600, description="Requested lifetime; policy clamps it.")
    purpose: str = Field(min_length=5, max_length=200)
    attestation: Attestation = Field(default_factory=Attestation)


class LifecycleStepView(BaseModel):
    model_config = Strict
    stage: Literal["requested", "attested", "issued", "used", "expired", "denied"]
    at: datetime
    detail: str


class TokenClaimsView(BaseModel):
    """The claims of an issued token. The token string itself is returned once, next to this view."""

    model_config = Strict
    jti: str
    sub: str
    iss: str
    aud: str
    scope: list[str]
    tenant_id: str
    task_id: str
    tool: str
    iat: int
    exp: int


class TokenResponse(BaseModel):
    model_config = Strict
    token: str = Field(description="Bearer token. Returned once; never stored or logged by the broker.")
    token_type: Literal["Bearer"] = "Bearer"
    expires_at: datetime
    ttl_applied: int
    fingerprint: str
    claims: TokenClaimsView
    lifecycle: list[LifecycleStepView]


class ToolInvokeRequest(BaseModel):
    model_config = Strict
    arguments: dict = Field(default_factory=dict, description="Tool arguments, validated by the tool's model.")


class ToolInvokeResponse(BaseModel):
    model_config = Strict
    tool: str
    outcome: Literal["succeeded", "replayed"]
    result: dict
    attempts: int
    jti: str
    task_id: str
    request_id: str


class IdentityView(BaseModel):
    model_config = Strict
    spiffe_id: str
    display_name: str
    tenant_id: str
    max_ttl_seconds: int
    selectors: dict[str, str]
    tool_scopes: dict[str, list[str]]


class ToolView(BaseModel):
    model_config = Strict
    name: str
    audience: str
    required_scope: str
    side_effect: bool
    requires_idempotency_key: bool
    description: str


class IssuedTokenView(BaseModel):
    """Token metadata. Never the token. The fingerprint is a truncated SHA-256 of the token."""

    model_config = Strict
    jti: str
    subject: str
    tenant_id: str
    tool: str
    audience: str
    scopes: list[str]
    task_id: str
    issued_at: datetime
    expires_at: datetime
    status: Literal["active", "expired"]
    fingerprint: str
    use_count: int
    last_used_at: datetime | None


class AuditEventView(BaseModel):
    model_config = Strict
    id: int
    request_id: str
    tenant_id: str
    actor: str
    action: str
    resource: str
    decision: Literal["allow", "deny", "info"]
    code: str
    policy_version: str
    detail: dict
    created_at: datetime


class HealthStatus(BaseModel):
    model_config = Strict
    status: Literal["ok", "degraded"]
    service: str
    version: str
    policy_version: str


class ErrorBody(BaseModel):
    code: str
    message: str
    retryable: bool


class ErrorResponse(BaseModel):
    model_config = Strict
    error: ErrorBody
    request_id: str


class CodeModuleView(BaseModel):
    model_config = Strict
    module: str
    path: str
    source: str
