"""Structured audit events. Each row names the actor, action, resource, decision, code and policy version.

Actors are caller names or SPIFFE IDs. Tokens are never passed in. The detail is redacted before it is stored.
"""

import logging
from typing import Any

from .config import POLICY_VERSION
from .db import Store
from .redaction import redact_fields

log = logging.getLogger("p32.audit")


async def audit_event(
    store: Store,
    *,
    request_id: str,
    tenant_id: str,
    actor: str,
    action: str,
    resource: str,
    decision: str,
    code: str,
    detail: dict[str, Any] | None = None,
) -> None:
    payload = redact_fields(detail or {})
    await store.insert_audit(
        request_id=request_id,
        tenant_id=tenant_id,
        actor=actor,
        action=action,
        resource=resource,
        decision=decision,
        code=code,
        policy_version=POLICY_VERSION,
        detail=payload,
    )
    log.info("audit action=%s decision=%s code=%s resource=%s", action, decision, code, resource)
