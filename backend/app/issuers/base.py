"""The signing contract. A signer turns claims into a compact JWS and publishes what verifiers need."""

from typing import Any, Protocol


class TokenSigner(Protocol):
    name: str
    kid: str

    def sign(self, claims: dict[str, Any]) -> str: ...

    def public_key(self) -> Any: ...

    def jwks(self) -> dict[str, Any]: ...
