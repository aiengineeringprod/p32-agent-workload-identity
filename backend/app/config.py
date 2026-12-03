"""Runtime configuration. Secrets come from the environment; nothing secret is committed.

Fixture mode (the default) uses the SPIFFE-style registry as the identity source and a local RS256 signing
key that lives only in process memory. Azure settings are documented in deploy/azure and are not live here.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

SERVICE_NAME = "p32-agent-workload-identity"
SERVICE_VERSION = "1.0.0"
POLICY_VERSION = "2026-12-03.1"
CONTRACT_VERSION = "1.0.0"
TOKEN_KID = "p32-local-signing-1"
APP_DIR = Path(__file__).resolve().parent
FIXTURE_DIR = APP_DIR.parent / "fixtures"


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    return default if raw is None else raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return default if raw is None or raw.strip() == "" else int(raw)


def _auth_keys(raw: str) -> dict[str, dict[str, str]]:
    """AUTH_KEYS is a JSON object: {"<api key>": {"tenant_id": "...", "caller": "...", "role": "operator|auditor"}}."""
    if not raw.strip():
        return {}
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("AUTH_KEYS must be a JSON object")
    for key, value in parsed.items():
        if value.get("role") not in {"operator", "auditor"}:
            raise ValueError(f"unknown role for key entry {key[:4]}...")
    return parsed


@dataclass(frozen=True)
class Settings:
    database_url: str
    auth_keys: dict[str, dict[str, str]] = field(default_factory=dict)
    # Token contract. iss is the broker; every audience is one tool resource.
    token_issuer: str = "http://broker.p32.test"
    audience_prefix: str = "p32://tools/"
    trust_domain: str = "p32.test"
    # Lifetime policy in seconds. Tokens are short-lived by design; leeway is zero so expiry is exact.
    min_ttl_seconds: int = 5
    default_ttl_seconds: int = 30
    max_ttl_seconds: int = 300
    token_leeway_seconds: int = 0
    # Adapters. Fixture values are the only ones implemented; the Azure values are documented production paths.
    identity_source: str = "spiffe_registry"
    token_issuer_kind: str = "local_signing"
    registry_path: Path = FIXTURE_DIR / "registry.json"
    tenant_data_path: Path = FIXTURE_DIR / "tenant_data.json"
    # Tool execution: a total deadline per call, a per-attempt timeout for reads, and bounded read retries.
    tool_deadline_ms: int = 1500
    read_attempt_timeout_ms: int = 300
    read_retries: int = 2
    # Fault injection simulates downstream timeouts. Fixture-only; refused when this flag is off.
    fault_injection: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.getenv("DATABASE_URL", "postgresql+asyncpg://p32@localhost:55456/p32"),
            auth_keys=_auth_keys(os.getenv("AUTH_KEYS", "")),
            token_issuer=os.getenv("TOKEN_ISSUER", "http://broker.p32.test"),
            audience_prefix=os.getenv("AUDIENCE_PREFIX", "p32://tools/"),
            trust_domain=os.getenv("TRUST_DOMAIN", "p32.test"),
            min_ttl_seconds=_int("TOKEN_MIN_TTL_SECONDS", 5),
            default_ttl_seconds=_int("TOKEN_DEFAULT_TTL_SECONDS", 30),
            max_ttl_seconds=_int("TOKEN_MAX_TTL_SECONDS", 300),
            identity_source=os.getenv("IDENTITY_SOURCE", "spiffe_registry"),
            token_issuer_kind=os.getenv("TOKEN_ISSUER_KIND", "local_signing"),
            tool_deadline_ms=_int("TOOL_DEADLINE_MS", 1500),
            read_attempt_timeout_ms=_int("READ_ATTEMPT_TIMEOUT_MS", 300),
            read_retries=_int("READ_RETRIES", 2),
            fault_injection=_flag("FAULT_INJECTION", False),
        )
