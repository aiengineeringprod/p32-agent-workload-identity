"""Error envelope and taxonomy: {"error": {"code", "message"}, "request_id"}. Codes are stable API values."""

from dataclasses import dataclass

# code -> (HTTP status, retryable, category). Categories follow the PRD: validation, authentication,
# authorization, conflict, dependency timeout, rate limit, unknown remote outcome, internal.
TAXONOMY: dict[str, tuple[int, bool, str]] = {
    "validation_error": (400, False, "validation"),
    "ttl_out_of_range": (400, False, "validation"),
    "idempotency_key_required": (400, False, "validation"),
    "fault_injection_disabled": (400, False, "validation"),
    "tool_arguments_invalid": (400, False, "validation"),
    "authentication_required": (401, False, "authentication"),
    "invalid_api_key": (401, False, "authentication"),
    "attestation_failed": (401, False, "authentication"),
    "token_invalid": (401, False, "authentication"),
    "token_expired": (401, False, "authentication"),
    "wrong_audience": (401, False, "authentication"),
    "tenant_mismatch": (403, False, "authorization"),
    "role_forbidden": (403, False, "authorization"),
    "unknown_identity": (403, False, "authorization"),
    "tool_not_permitted": (403, False, "authorization"),
    "scope_escalation": (403, False, "authorization"),
    "insufficient_scope": (403, False, "authorization"),
    "task_mismatch": (403, False, "authorization"),
    "tool_not_found": (404, False, "validation"),
    "idempotency_conflict": (409, False, "conflict"),
    "request_in_progress": (409, True, "conflict"),
    "dependency_timeout": (504, True, "dependency_timeout"),
    "unknown_remote_outcome": (502, False, "unknown_outcome"),
    "source_unavailable": (503, True, "internal"),
    "store_unavailable": (503, True, "internal"),
    "issuer_unavailable": (503, True, "internal"),
    "internal_error": (500, False, "internal"),
}


@dataclass
class DomainError(Exception):
    code: str
    message: str
    detail: dict | None = None

    @property
    def status(self) -> int:
        return TAXONOMY.get(self.code, (500, False, "internal"))[0]

    @property
    def retryable(self) -> bool:
        return TAXONOMY.get(self.code, (500, False, "internal"))[1]


def envelope(code: str, message: str, request_id: str) -> dict:
    return {
        "error": {"code": code, "message": message, "retryable": TAXONOMY.get(code, (0, False, ""))[1]},
        "request_id": request_id,
    }
