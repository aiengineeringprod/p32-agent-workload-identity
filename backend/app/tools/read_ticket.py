"""Read one support ticket. Read-only, so the downstream read may be retried within the deadline."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..downstream.resilience import run_read_with_retries
from ..telemetry import downstream_retries
from .base import ToolContext, ToolOutcome, ToolSpec, require_fault_injection_enabled


class ReadTicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: str = Field(pattern=r"^TCK-\d{4}$")
    fault: Literal["none", "timeout_once", "timeout_always"] = "none"


class ReadTicket:
    spec = ToolSpec(
        name="read_ticket",
        title="Read a support ticket",
        required_scope="tickets.read",
        side_effect=False,
        requires_idempotency_key=False,
        description="Returns subject, status and priority of one ticket in the caller's tenant.",
    )
    Args = ReadTicketArgs

    async def run(self, args: ReadTicketArgs, ctx: ToolContext) -> ToolOutcome:
        require_fault_injection_enabled(args.fault, ctx)
        value, attempts = await run_read_with_retries(
            lambda attempt: ctx.services.directory.read_ticket(ctx.tenant_id, args.ticket_id, args.fault, attempt),
            attempt_timeout_s=ctx.settings.read_attempt_timeout_ms / 1000,
            retries=ctx.settings.read_retries,
            deadline_s=ctx.deadline_s,
            on_retry=lambda: downstream_retries.labels(tool=self.spec.name).inc(),
        )
        return ToolOutcome(result={"ticket": value}, attempts=attempts)
