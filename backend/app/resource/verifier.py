"""Bearer verification at the tool boundary. Each check is explicit; the first failure is the answer.

Order: algorithm RS256 only, kid, signature, issuer, audience (this tool), expiry, then not-before. Scope and
task binding are checked by the invocation path after the token itself is trusted.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import jwt

from ..errors import DomainError
from ..issuers.base import TokenSigner
from ..redaction import fingerprint

REQUIRED_CLAIMS = ("sub", "iss", "aud", "exp", "iat", "jti", "tenant_id", "task_id", "tool", "scope")


@dataclass(frozen=True)
class VerifiedToken:
    claims: dict[str, Any]
    fingerprint: str


def _refuse(reason: str, message: str) -> DomainError:
    return DomainError("token_invalid", message, {"reason": reason})


class TokenVerifier:
    def __init__(
        self, signer: TokenSigner, issuer: str, leeway_seconds: int = 0, clock: Callable[[], float] = time.time
    ):
        self._signer = signer
        self._issuer = issuer
        self._leeway = leeway_seconds
        self._clock = clock

    def verify(self, token: str, expected_audience: str) -> VerifiedToken:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise _refuse("malformed", "The bearer token is malformed.") from exc
        if header.get("alg") != "RS256":
            raise _refuse("algorithm_not_allowed", "Only RS256 tokens are accepted.")
        if header.get("kid") != self._signer.kid:
            raise _refuse("unknown_key", "The token was signed with an unknown key.")
        try:
            claims = jwt.decode(
                token,
                key=self._signer.public_key(),
                algorithms=["RS256"],
                options={
                    "verify_signature": True,
                    "verify_exp": False,
                    "verify_aud": False,
                    "verify_iss": False,
                    "verify_iat": False,
                    "verify_nbf": False,
                },
            )
        except jwt.PyJWTError as exc:
            raise _refuse("bad_signature", "The token signature does not verify.") from exc
        missing = [name for name in REQUIRED_CLAIMS if name not in claims]
        if missing:
            raise _refuse("missing_claim", "A required claim is missing.")
        if claims["iss"] != self._issuer:
            raise _refuse("wrong_issuer", "The token was not issued by this broker.")
        if claims["aud"] != expected_audience:
            raise DomainError(
                "wrong_audience", "This token is not issued for this tool.", {"expected_audience": expected_audience}
            )
        now = self._clock()
        if now >= claims["exp"] + self._leeway:
            raise DomainError("token_expired", "The token has expired. Request a new one for this task.")
        if claims["iat"] > now + self._leeway:
            raise _refuse("not_yet_valid", "The token is not yet valid.")
        return VerifiedToken(claims=claims, fingerprint=fingerprint(token))
