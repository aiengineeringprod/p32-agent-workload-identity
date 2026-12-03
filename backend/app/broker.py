"""The token broker: request -> attest -> issue. Each stage is recorded and the transitions are validated.

Issuance is a side effect, so every decision is audited, denials included. The raw token is returned once in
the response. It is not stored, logged or put into a span; only its fingerprint and claims are recorded.
"""

import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from .audit import audit_event
from .config import Settings
from .contracts import LifecycleStepView, TokenClaimsView, TokenRequest, TokenResponse
from .db import Store
from .errors import DomainError
from .identity.model import WorkloadEntry
from .issuers.base import TokenSigner
from .lifecycle import Stage, transition
from .policy import evaluate
from .redaction import fingerprint
from .telemetry import token_refusals, tokens_issued, tracer
from .tools import TOOLS


class TokenBroker:
    def __init__(
        self, settings: Settings, source, signer: TokenSigner, store: Store, clock: Callable[[], float] = time.time
    ):
        self._settings = settings
        self._source = source
        self._signer = signer
        self._store = store
        self._clock = clock

    def identities_for(self, tenant_id: str) -> list[WorkloadEntry]:
        return [entry for entry in self._source.identities() if entry.tenant_id == tenant_id]

    async def _deny(
        self,
        error: DomainError,
        *,
        stage: str,
        tool: str,
        request_id: str,
        tenant_id: str,
        actor: str,
        resource: str,
        detail: dict,
    ) -> DomainError:
        token_refusals.labels(stage=stage, code=error.code).inc()
        tokens_issued.labels(tool=tool, outcome=error.code).inc()
        await audit_event(
            self._store,
            request_id=request_id,
            tenant_id=tenant_id,
            actor=actor,
            action="token.issue",
            resource=resource,
            decision="deny",
            code=error.code,
            detail=detail,
        )
        return error

    async def issue(self, req: TokenRequest, *, caller_tenant: str, caller_name: str, request_id: str) -> TokenResponse:
        steps: list[LifecycleStepView] = []
        stage = Stage.REQUESTED

        def record(new_stage: Stage, detail: str) -> None:
            steps.append(LifecycleStepView(stage=new_stage.value, at=self._now(), detail=detail))

        resource = f"{req.tool}:{req.agent_id}"
        actor = f"caller:{caller_name}"
        record(Stage.REQUESTED, f"agent {req.agent_id} asks for a {req.tool} token for task {req.task_id}")
        with tracer.start_as_current_span("token.issue") as span:
            span.set_attribute("p32.tool", req.tool)
            span.set_attribute("p32.task_id", req.task_id)
            if req.tool not in TOOLS:
                raise await self._deny(
                    DomainError("tool_not_found", "No tool with that name is registered."),
                    stage="request",
                    tool=req.tool,
                    request_id=request_id,
                    tenant_id=caller_tenant,
                    actor=actor,
                    resource=resource,
                    detail={"task_id": req.task_id},
                )
            tool = TOOLS[req.tool]
            try:
                entry = await self._source.attest(req.agent_id, req.attestation.selectors)
            except DomainError as error:
                raise await self._deny(
                    error,
                    stage="attest",
                    tool=req.tool,
                    request_id=request_id,
                    tenant_id=caller_tenant,
                    actor=actor,
                    resource=resource,
                    detail={"task_id": req.task_id},
                ) from error
            stage = transition(stage, Stage.ATTESTED)
            record(Stage.ATTESTED, f"workload attested by {self._source.name}")

            decision = evaluate(
                entry, caller_tenant, req.tool, tool.spec.required_scope, req.scopes, req.ttl_seconds, self._settings
            )
            if not decision.allowed:
                error = DomainError(decision.code or "tool_not_permitted", decision.message)
                raise await self._deny(
                    error,
                    stage="policy",
                    tool=req.tool,
                    request_id=request_id,
                    tenant_id=caller_tenant,
                    actor=actor,
                    resource=resource,
                    detail={"task_id": req.task_id, "requested_scopes": req.scopes},
                )

            issued_at = int(self._clock())
            expires_at = issued_at + decision.ttl_applied
            jti = uuid.uuid4().hex
            claims = {
                "iss": self._settings.token_issuer,
                "sub": entry.spiffe_id,
                "aud": f"{self._settings.audience_prefix}{req.tool}",
                "iat": issued_at,
                "nbf": issued_at,
                "exp": expires_at,
                "jti": jti,
                "scope": decision.scope,
                "tenant_id": entry.tenant_id,
                "task_id": req.task_id,
                "tool": req.tool,
            }
            token = self._signer.sign(claims)
            token_fp = fingerprint(token)
            issued_dt = datetime.fromtimestamp(issued_at, tz=UTC)
            expires_dt = datetime.fromtimestamp(expires_at, tz=UTC)
            await self._store.insert_issued(
                {
                    "jti": jti,
                    "subject": entry.spiffe_id,
                    "tenant_id": entry.tenant_id,
                    "tool": req.tool,
                    "audience": claims["aud"],
                    "scopes": decision.scope,
                    "task_id": req.task_id,
                    "issued_at": issued_dt,
                    "expires_at": expires_dt,
                    "fingerprint": token_fp,
                }
            )
            stage = transition(stage, Stage.ISSUED)
            record(Stage.ISSUED, f"RS256 token, audience {claims['aud']}, lifetime {decision.ttl_applied}s")
            await audit_event(
                self._store,
                request_id=request_id,
                tenant_id=entry.tenant_id,
                actor=actor,
                action="token.issue",
                resource=resource,
                decision="allow",
                code="issued",
                detail={
                    "jti": jti,
                    "task_id": req.task_id,
                    "scope": decision.scope,
                    "ttl_applied": decision.ttl_applied,
                    "fingerprint": token_fp,
                },
            )
            tokens_issued.labels(tool=req.tool, outcome="issued").inc()
            span.set_attribute("p32.token_fingerprint", token_fp)

        return TokenResponse(
            token=token,
            expires_at=expires_dt,
            ttl_applied=decision.ttl_applied,
            fingerprint=token_fp,
            claims=TokenClaimsView(
                jti=jti,
                sub=entry.spiffe_id,
                iss=claims["iss"],
                aud=claims["aud"],
                scope=decision.scope.split(),
                tenant_id=entry.tenant_id,
                task_id=req.task_id,
                tool=req.tool,
                iat=issued_at,
                exp=expires_at,
            ),
            lifecycle=steps,
        )

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self._clock(), tz=UTC)
