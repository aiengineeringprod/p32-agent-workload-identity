"""Redaction for logs, spans, audit detail and responses. Full tokens never leave the process except once,
in the token issuance response, and are never written to storage."""

import hashlib
import logging
import re
from typing import Any

REDACTED = "[REDACTED]"
SECRET_KEYS = {"authorization", "token", "access_token", "password", "secret", "api_key", "x-api-key", "bearer"}
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")
_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")


def redact_text(text: str) -> str:
    return _BEARER.sub(f"Bearer {REDACTED}", _JWT.sub(REDACTED, text))


def redact_fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: (REDACTED if str(k).lower() in SECRET_KEYS else redact_fields(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_fields(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def fingerprint(token: str) -> str:
    """A non-reversible identifier for a token: the first 12 hex digits of its SHA-256. Safe to store and log."""
    return hashlib.sha256(token.encode()).hexdigest()[:12]


class RedactionFilter(logging.Filter):
    """Scrubs every log record before any handler formats it, so a stray token in a message is masked."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        record.msg = redact_text(message)
        record.args = ()
        return True


def install_log_redaction() -> None:
    for handler in logging.getLogger().handlers:
        handler.addFilter(RedactionFilter())
    logging.getLogger("p32").addFilter(RedactionFilter())
