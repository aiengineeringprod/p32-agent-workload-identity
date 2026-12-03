"""Fixture token issuer: an RS256 key generated in process memory. It is never written to disk.

Every process gets a new key, so tokens do not survive a restart. That is intended for a fixture. Production
issuance uses the identity provider in issuers/entra_workload.py instead.
"""

from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from ..config import TOKEN_KID


class LocalSigningIssuer:
    name = "local_signing"

    def __init__(self) -> None:
        self.kid = TOKEN_KID
        self._private = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def sign(self, claims: dict[str, Any]) -> str:
        return jwt.encode(claims, key=self._private, algorithm="RS256", headers={"kid": self.kid})

    def public_key(self) -> Any:
        return self._private.public_key()

    def jwks(self) -> dict[str, Any]:
        public = jwt.algorithms.RSAAlgorithm.to_jwk(self._private.public_key(), as_dict=True)
        public.update({"kid": self.kid, "use": "sig", "alg": "RS256"})
        return {"keys": [public]}
