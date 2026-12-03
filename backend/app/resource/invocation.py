"""Tool invocation: verify the bearer for this tool, check scope and task binding, run the tool under a deadline.

Refusals before the tool runs are audited when the token could be verified. Unverifiable tokens are counted
in metrics and logged without a tenant, because their claims cannot be trusted.
"""

import asyncio
import time
from datetime import UTC, datetime

from pydantic import ValidationError

from ..contracts import ToolInvokeResponse
from ..errors import DomainError
from ..redaction import fingerprint
from ..telemetry import token_refusals, tool_calls, tool_latency, tracer
from ..tools import TOOLS
from ..tools.base import ToolContext


def audience_for(tool_name: str, prefix: str) -> str:
    return f"{prefix}{tool_name}"


async def invoke(
    services,
    *,
    token: str | None,
    tool_name: str,
    task_id: str | None,
    idempotency_key: str | None,
    arguments: dict,
    request_id: str,
) -> ToolInvokeResponse:
    settings = services.settings
    tool = TOOLS.get(tool_name)
    if tool is None:
        raise DomainError("tool_not_found", "No tool with that name is registered.")
    if not token:
        raise DomainError("authentication_required", "A bearer token is required for tool calls.")
    expected = audience_for(tool_name, settings.audience_prefix)
    start = time.perf_counter()
    with tracer.start_as_current_span("tool.invoke") as span:
        span.set_attribute("p32.tool", tool_name)
        span.set_attribute("p32.token_fingerprint", fingerprint(token))
        try:
            verified = services.verifier.verify(token, expected_audience=expected)
        except DomainError as error:
            token_refusals.labels(stage="use", code=error.code).inc()
            tool_calls.labels(tool=tool_name, outcome=error.code).inc()
            raise
        claims = verified.claims
        tenant, subject, jti = claims["tenant_id"], claims["sub"], claims["jti"]
        scopes = claims["scope"].split()

        async def refuse(error: DomainError) -> DomainError:
            token_refusals.labels(stage="use", code=error.code).inc()
            tool_calls.labels(tool=tool_name, outcome=error.code).inc()
            await services.audit(
                request_id=request_id,
                tenant_id=tenant,
                actor=f"agent:{subject}",
                action="tool.invoke",
                resource=f"{tool_name}/{jti}",
                decision="deny",
                code=error.code,
                detail={"task_id": task_id or "", "fingerprint": verified.fingerprint},
            )
            return error

        if tool.spec.required_scope not in scopes:
            raise await refuse(DomainError("insufficient_scope", f"The token lacks {tool.spec.required_scope}."))
        if task_id != claims["task_id"]:
            raise await refuse(DomainError("task_mismatch", "The X-Task-Id header does not match the token's task."))
        if tool.spec.requires_idempotency_key and not idempotency_key:
            raise DomainError("idempotency_key_required", "This tool needs an Idempotency-Key header.")
        try:
            args = tool.Args.model_validate(arguments)
        except ValidationError as exc:
            raise DomainError(
                "tool_arguments_invalid",
                "The tool arguments failed validation.",
                {"fields": sorted({str(e["loc"][0]) for e in exc.errors() if e["loc"]})},
            ) from exc

        ctx = ToolContext(
            tenant_id=tenant,
            subject=subject,
            task_id=claims["task_id"],
            request_id=request_id,
            idempotency_key=idempotency_key,
            deadline_s=settings.tool_deadline_ms / 1000,
            settings=settings,
            services=services,
        )
        try:
            # The outer budget is slightly longer than the tool's own deadline, so the tool reports its specific
            # outcome (for example unknown_remote_outcome) before the generic deadline fires.
            outcome = await asyncio.wait_for(tool.run(args, ctx), timeout=ctx.deadline_s + 0.5)
        except TimeoutError as exc:
            error = DomainError("dependency_timeout", "The tool exceeded its total deadline.")
            raise await refuse(error) from exc
        except DomainError as error:
            raise await refuse(error) from error
        await services.store.touch_used(jti, tenant, datetime.fromtimestamp(services.clock(), tz=UTC))
        code = "replayed" if outcome.replayed else "succeeded"
        tool_calls.labels(tool=tool_name, outcome=code).inc()
        tool_latency.labels(tool=tool_name).observe(time.perf_counter() - start)
        await services.audit(
            request_id=request_id,
            tenant_id=tenant,
            actor=f"agent:{subject}",
            action="tool.invoke",
            resource=f"{tool_name}/{jti}",
            decision="allow",
            code=code,
            detail={"task_id": claims["task_id"], "attempts": outcome.attempts, "fingerprint": verified.fingerprint},
        )
        return ToolInvokeResponse(
            tool=tool_name,
            outcome="replayed" if outcome.replayed else "succeeded",
            result=outcome.result,
            attempts=outcome.attempts,
            jti=jti,
            task_id=claims["task_id"],
            request_id=request_id,
        )
