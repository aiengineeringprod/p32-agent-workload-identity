import time

import jwt
import pytest

from app.errors import DomainError
from app.issuers.local_signing import LocalSigningIssuer
from app.resource.verifier import TokenVerifier

ISSUER = "http://broker.p32.test"
AUD = "p32://tools/read_ticket"


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def signer():
    return LocalSigningIssuer()


def claims(now, **overrides):
    base = {
        "iss": ISSUER,
        "sub": "spiffe://p32.test/agent/research-reader",
        "aud": AUD,
        "iat": int(now),
        "nbf": int(now),
        "exp": int(now) + 30,
        "jti": "j1",
        "scope": "tickets.read",
        "tenant_id": "acme-corp",
        "task_id": "task-1",
        "tool": "read_ticket",
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


def verifier(signer, now):
    return TokenVerifier(signer, ISSUER, leeway_seconds=0, clock=Clock(now))


def reason(error: DomainError) -> str:
    return error.detail.get("reason") if error.detail else error.code


def test_a_valid_token_verifies_for_its_own_audience(signer):
    now = time.time()
    token = signer.sign(claims(now))
    verified = verifier(signer, now).verify(token, AUD)
    assert verified.claims["jti"] == "j1" and len(verified.fingerprint) == 12


def test_wrong_audience_is_refused_with_its_own_code(signer):
    now = time.time()
    token = signer.sign(claims(now))
    with pytest.raises(DomainError) as info:
        verifier(signer, now).verify(token, "p32://tools/issue_refund")
    assert info.value.code == "wrong_audience"


def test_expiry_is_exact(signer):
    now = time.time()
    token = signer.sign(claims(now, exp=int(now) + 5))
    verifier(signer, now + 4).verify(token, AUD)
    with pytest.raises(DomainError) as info:
        verifier(signer, now + 5).verify(token, AUD)
    assert info.value.code == "token_expired"


def test_alg_none_is_refused_before_any_key_is_used(signer):
    token = jwt.encode(claims(time.time()), key=None, algorithm="none", headers={"kid": signer.kid})
    with pytest.raises(DomainError) as info:
        verifier(signer, time.time()).verify(token, AUD)
    assert info.value.code == "token_invalid" and reason(info.value) == "algorithm_not_allowed"


def test_hs256_is_refused(signer):
    token = jwt.encode(
        claims(time.time()),
        key="shared-secret-not-used-0123456789abcdef",
        algorithm="HS256",
        headers={"kid": signer.kid},
    )
    with pytest.raises(DomainError) as info:
        verifier(signer, time.time()).verify(token, AUD)
    assert reason(info.value) == "algorithm_not_allowed"


def test_signature_from_another_key_is_refused(signer):
    rogue = LocalSigningIssuer()
    token = jwt.encode(claims(time.time()), key=rogue._private, algorithm="RS256", headers={"kid": signer.kid})
    with pytest.raises(DomainError) as info:
        verifier(signer, time.time()).verify(token, AUD)
    assert info.value.code == "token_invalid" and reason(info.value) == "bad_signature"


def test_unknown_kid_is_refused(signer):
    token = jwt.encode(claims(time.time()), key=signer._private, algorithm="RS256", headers={"kid": "other"})
    with pytest.raises(DomainError) as info:
        verifier(signer, time.time()).verify(token, AUD)
    assert reason(info.value) == "unknown_key"


def test_wrong_issuer_is_refused(signer):
    now = time.time()
    token = signer.sign(claims(now, iss="https://evil.example"))
    with pytest.raises(DomainError) as info:
        verifier(signer, now).verify(token, AUD)
    assert reason(info.value) == "wrong_issuer"


def test_missing_required_claim_is_refused(signer):
    now = time.time()
    token = signer.sign(claims(now, task_id=None))
    with pytest.raises(DomainError) as info:
        verifier(signer, now).verify(token, AUD)
    assert reason(info.value) == "missing_claim"


def test_not_yet_valid_is_refused(signer):
    now = time.time()
    token = signer.sign(claims(now + 600))
    with pytest.raises(DomainError) as info:
        verifier(signer, now).verify(token, AUD)
    assert reason(info.value) == "not_yet_valid"


def test_malformed_input_is_refused(signer):
    with pytest.raises(DomainError) as info:
        verifier(signer, time.time()).verify("not-a-jwt", AUD)
    assert reason(info.value) == "malformed"
