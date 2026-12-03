"""Fixture payments ledger. It commits refunds in memory and honours the idempotency key it is given.

Two faults show the two unknown-outcome shapes. timeout_before_commit hangs before anything is posted.
timeout_after_commit posts the refund and then loses the acknowledgement. The caller cannot tell them apart,
which is why the tool records the outcome as unknown and reconciles by reading the ledger.
"""

import asyncio
from typing import Any

from .resilience import HANG_SECONDS


class PaymentsLedger:
    def __init__(self) -> None:
        self._refunds: dict[tuple[str, str], dict[str, Any]] = {}
        self._sequence = 0

    async def find(self, tenant_id: str, idempotency_key: str) -> dict[str, Any] | None:
        return self._refunds.get((tenant_id, idempotency_key))

    async def post_refund(
        self, tenant_id: str, idempotency_key: str, customer_id: str, amount_cents: int, reason: str, fault: str
    ) -> dict[str, Any]:
        existing = self._refunds.get((tenant_id, idempotency_key))
        if existing is not None:
            return existing
        if fault == "timeout_before_commit":
            await asyncio.sleep(HANG_SECONDS)
        self._sequence += 1
        record = {
            "refund_id": f"RFD-{self._sequence:05d}",
            "customer_id": customer_id,
            "amount_cents": amount_cents,
            "reason": reason,
            "status": "posted",
        }
        self._refunds[(tenant_id, idempotency_key)] = record
        if fault == "timeout_after_commit":
            await asyncio.sleep(HANG_SECONDS)
        return record
