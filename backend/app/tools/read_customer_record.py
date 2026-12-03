"""Read a minimised customer record. Read-only; retries are bounded like read_ticket."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..downstream.resilience import run_read_with_retries
from ..telemetry import downstream_retries
from .base import ToolContext, ToolOutcome, ToolSpec, require_fault_injection_enabled


class ReadCustomerArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(pattern=r"^CUS-\d{4}$")
    fault: Literal["none", "timeout_once", "timeout_always"] = "none"


class ReadCustomerRecord:
    spec = ToolSpec(
        name="read_customer_record",
        title="Read a customer record (minimised)",
        required_scope="customers.read",
        side_effect=False,
        requires_idempotency_key=False,
        description="Returns id, name, plan and status. Contact details are never returned to an agent.",
    )
    Args = ReadCustomerArgs

    async def run(self, args: ReadCustomerArgs, ctx: ToolContext) -> ToolOutcome:
        require_fault_injection_enabled(args.fault, ctx)
        value, attempts = await run_read_with_retries(
            lambda attempt: ctx.services.directory.read_customer(ctx.tenant_id, args.customer_id, args.fault, attempt),
            attempt_timeout_s=ctx.settings.read_attempt_timeout_ms / 1000,
            retries=ctx.settings.read_retries,
            deadline_s=ctx.deadline_s,
            on_retry=lambda: downstream_retries.labels(tool=self.spec.name).inc(),
        )
        return ToolOutcome(result={"customer": value}, attempts=attempts)
