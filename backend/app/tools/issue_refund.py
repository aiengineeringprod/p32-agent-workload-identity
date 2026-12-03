"""Issue a refund. A side effect, so it needs an Idempotency-Key and is never retried blindly.

The key and a hash of the arguments are stored before the ledger is called. A completed key replays the stored
result. A key whose outcome is unknown is reconciled against the ledger before anything is posted again.
"""

import asyncio
import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..errors import DomainError
from .base import ToolContext, ToolOutcome, ToolSpec, require_fault_injection_enabled


class IssueRefundArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(pattern=r"^CUS-\d{4}$")
    amount_cents: int = Field(ge=1, le=50_000)
    reason: str = Field(min_length=5, max_length=120)
    fault: Literal["none", "timeout_before_commit", "timeout_after_commit"] = "none"


class IssueRefund:
    spec = ToolSpec(
        name="issue_refund",
        title="Issue a refund",
        required_scope="payments.refund",
        side_effect=True,
        requires_idempotency_key=True,
        description="Posts one refund to the tenant's ledger. Requires an Idempotency-Key header.",
    )
    Args = IssueRefundArgs

    async def run(self, args: IssueRefundArgs, ctx: ToolContext) -> ToolOutcome:
        require_fault_injection_enabled(args.fault, ctx)
        key = ctx.idempotency_key or ""
        store = ctx.services.store
        ledger = ctx.services.ledger
        request_hash = hashlib.sha256(
            json.dumps({"tool": self.spec.name, "args": args.model_dump()}, sort_keys=True).encode()
        ).hexdigest()

        existing = await store.reserve_idempotency(ctx.tenant_id, key, self.spec.name, request_hash)
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise DomainError("idempotency_conflict", "This Idempotency-Key was used with different arguments.")
            if existing["state"] == "completed":
                return ToolOutcome(result=existing["response"], attempts=0, replayed=True)
            if existing["state"] == "in_progress":
                raise DomainError("request_in_progress", "A request with this Idempotency-Key is still running.")
            # State unknown: the ledger decides. If it holds the refund, return it. If not, nothing was posted.
            found = await ledger.find(ctx.tenant_id, key)
            if found is not None:
                stored = {"refund": found}
                await store.finish_idempotency(ctx.tenant_id, key, "completed", stored)
                return ToolOutcome(result=stored, attempts=0, replayed=True)
            await store.finish_idempotency(ctx.tenant_id, key, "in_progress", None)

        settled = False
        try:
            record = await asyncio.wait_for(
                ledger.post_refund(ctx.tenant_id, key, args.customer_id, args.amount_cents, args.reason, args.fault),
                timeout=ctx.deadline_s,
            )
        except TimeoutError as exc:
            await store.finish_idempotency(ctx.tenant_id, key, "unknown", None)
            settled = True
            raise DomainError(
                "unknown_remote_outcome",
                "The ledger did not acknowledge the refund, so it may have been posted. Reconcile by retrying with "
                "the same Idempotency-Key and the same body. Do not change the request.",
            ) from exc
        finally:
            # Any other exit, including cancellation by the outer deadline, must not leave the key in progress.
            if not settled and "record" not in locals():
                await store.finish_idempotency(ctx.tenant_id, key, "unknown", None)
        stored = {"refund": record}
        await store.finish_idempotency(ctx.tenant_id, key, "completed", stored)
        return ToolOutcome(result=stored, attempts=1)
