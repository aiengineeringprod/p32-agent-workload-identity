"""Tenant-scoped persistence: issued-token metadata, audit events and idempotency records.

The store holds metadata and fingerprints only. Every query that reads tenant data filters by tenant_id.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from .redaction import redact_fields

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class Store:
    def __init__(self, database_url: str):
        self.engine: AsyncEngine = create_async_engine(database_url, pool_pre_ping=True)

    async def init_schema(self) -> None:
        statements = [s.strip() for s in SCHEMA_PATH.read_text().split(";") if s.strip()]
        statements = [s for s in statements if not s.startswith("--") or "\n" in s]
        async with self.engine.begin() as conn:
            for statement in statements:
                await conn.execute(text(statement))

    async def ping(self) -> bool:
        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    async def dispose(self) -> None:
        await self.engine.dispose()

    async def insert_issued(self, row: dict[str, Any]) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO issued_tokens (jti, subject, tenant_id, tool, audience, scopes, task_id, "
                    "issued_at, expires_at, fingerprint) VALUES (:jti, :subject, :tenant_id, :tool, :audience, "
                    ":scopes, :task_id, :issued_at, :expires_at, :fingerprint)"
                ),
                row,
            )

    async def touch_used(self, jti: str, tenant_id: str, when: datetime) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE issued_tokens SET use_count = use_count + 1, last_used_at = :when "
                    "WHERE jti = :jti AND tenant_id = :tenant_id"
                ),
                {"jti": jti, "tenant_id": tenant_id, "when": when},
            )

    async def list_issued(self, tenant_id: str, now: datetime, limit: int = 50) -> list[dict[str, Any]]:
        async with self.engine.connect() as conn:
            rows = (
                (
                    await conn.execute(
                        text(
                            "SELECT jti, subject, tenant_id, tool, audience, scopes, task_id, issued_at, expires_at, "
                            "fingerprint, use_count, last_used_at FROM issued_tokens WHERE tenant_id = :tenant_id "
                            "ORDER BY issued_at DESC LIMIT :limit"
                        ),
                        {"tenant_id": tenant_id, "limit": limit},
                    )
                )
                .mappings()
                .all()
            )
        result = []
        for row in rows:
            item = dict(row)
            item["scopes"] = item["scopes"].split()
            item["issued_at"] = _utc(item["issued_at"])
            item["expires_at"] = _utc(item["expires_at"])
            item["last_used_at"] = _utc(item["last_used_at"])
            item["status"] = "expired" if now >= item["expires_at"] else "active"
            result.append(item)
        return result

    async def insert_audit(
        self,
        *,
        request_id: str,
        tenant_id: str,
        actor: str,
        action: str,
        resource: str,
        decision: str,
        code: str,
        policy_version: str,
        detail: dict,
    ) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO audit_events (request_id, tenant_id, actor, action, resource, decision, code, "
                    "policy_version, detail) VALUES (:request_id, :tenant_id, :actor, :action, :resource, "
                    ":decision, :code, :policy_version, CAST(:detail AS JSONB))"
                ),
                {
                    "request_id": request_id,
                    "tenant_id": tenant_id,
                    "actor": actor,
                    "action": action,
                    "resource": resource,
                    "decision": decision,
                    "code": code,
                    "policy_version": policy_version,
                    "detail": json.dumps(redact_fields(detail), sort_keys=True),
                },
            )

    async def list_audit(self, tenant_id: str, limit: int = 100) -> list[dict[str, Any]]:
        async with self.engine.connect() as conn:
            rows = (
                (
                    await conn.execute(
                        text(
                            "SELECT id, request_id, tenant_id, actor, action, resource, decision, code, policy_version, "
                            "detail, created_at FROM audit_events WHERE tenant_id = :tenant_id ORDER BY id DESC LIMIT :limit"
                        ),
                        {"tenant_id": tenant_id, "limit": limit},
                    )
                )
                .mappings()
                .all()
            )
        return [dict(row) | {"created_at": _utc(row["created_at"])} for row in rows]

    async def reserve_idempotency(
        self, tenant_id: str, key: str, tool: str, request_hash: str
    ) -> dict[str, Any] | None:
        """Insert an in_progress record. Returns None when this call owns the key, else the existing record."""
        async with self.engine.begin() as conn:
            inserted = (
                await conn.execute(
                    text(
                        "INSERT INTO idempotency_records (tenant_id, idem_key, tool, request_hash, state) "
                        "VALUES (:tenant_id, :key, :tool, :hash, 'in_progress') "
                        "ON CONFLICT (tenant_id, idem_key) DO NOTHING RETURNING idem_key"
                    ),
                    {"tenant_id": tenant_id, "key": key, "tool": tool, "hash": request_hash},
                )
            ).first()
            if inserted is not None:
                return None
            row = (
                (
                    await conn.execute(
                        text(
                            "SELECT tool, request_hash, state, response FROM idempotency_records "
                            "WHERE tenant_id = :tenant_id AND idem_key = :key"
                        ),
                        {"tenant_id": tenant_id, "key": key},
                    )
                )
                .mappings()
                .one()
            )
        item = dict(row)
        if isinstance(item["response"], str):
            item["response"] = json.loads(item["response"])
        return item

    async def finish_idempotency(self, tenant_id: str, key: str, state: str, response: dict | None) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE idempotency_records SET state = :state, response = CAST(:response AS JSONB), "
                    "updated_at = now() WHERE tenant_id = :tenant_id AND idem_key = :key"
                ),
                {
                    "state": state,
                    "response": json.dumps(response) if response is not None else None,
                    "tenant_id": tenant_id,
                    "key": key,
                },
            )
