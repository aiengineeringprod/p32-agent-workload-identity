"""The composition root: one object that holds the adapters, the broker and the verifier for a process."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .audit import audit_event
from .broker import TokenBroker
from .config import Settings
from .db import Store
from .downstream.payments import PaymentsLedger
from .downstream.tenant_directory import TenantDirectory
from .issuers.base import TokenSigner
from .resource.verifier import TokenVerifier


@dataclass
class Services:
    settings: Settings
    source: Any
    signer: TokenSigner
    store: Store
    directory: TenantDirectory
    ledger: PaymentsLedger
    broker: TokenBroker
    verifier: TokenVerifier
    clock: Callable[[], float] = time.time

    async def audit(self, **fields: Any) -> None:
        await audit_event(self.store, **fields)
