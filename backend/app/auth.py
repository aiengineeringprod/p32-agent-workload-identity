"""Control-plane authentication: an X-API-Key header maps to a tenant, a caller name and a role.

Agents never use this path. An agent proves its identity with attestation when it asks for a token, and
presents the bearer token to a tool. Keys come from the AUTH_KEYS JSON in the environment.
"""

from dataclasses import dataclass

from .errors import DomainError

ROLE_RANK = {"auditor": 1, "operator": 2}


@dataclass(frozen=True)
class Caller:
    tenant_id: str
    name: str
    role: str


def authenticate(auth_keys: dict[str, dict[str, str]], presented: str | None) -> Caller:
    if not presented:
        raise DomainError("authentication_required", "An X-API-Key header is required.")
    entry = None
    for key, value in auth_keys.items():
        # Compare every configured key so the response time does not reveal which key prefix matched.
        if _constant_time_equal(key, presented):
            entry = value
    if entry is None:
        raise DomainError("invalid_api_key", "The API key is not recognised.")
    return Caller(tenant_id=entry["tenant_id"], name=entry["caller"], role=entry["role"])


def require_role(caller: Caller, minimum: str) -> None:
    if ROLE_RANK[caller.role] < ROLE_RANK[minimum]:
        raise DomainError("role_forbidden", f"This operation needs the {minimum} role.")


def _constant_time_equal(a: str, b: str) -> bool:
    import hmac

    return hmac.compare_digest(a.encode(), b.encode())
