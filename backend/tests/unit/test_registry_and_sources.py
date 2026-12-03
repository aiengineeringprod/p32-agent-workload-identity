import json

import pytest

from app.config import FIXTURE_DIR
from app.errors import DomainError
from app.identity.sources.azure_managed_identity import AzureManagedIdentitySource
from app.identity.sources.spiffe_registry import SpiffeRegistrySource

RESEARCH = "spiffe://p32.test/agent/research-reader"
GOOD = {"k8s:namespace": "agents", "k8s:service_account": "research-reader", "image": "research-reader:1.4"}


@pytest.fixture
def registry():
    return SpiffeRegistrySource(FIXTURE_DIR / "registry.json", "p32.test")


async def test_a_registered_workload_with_matching_selectors_is_attested(registry):
    entry = await registry.attest(RESEARCH, GOOD)
    assert entry.tenant_id == "acme-corp" and entry.max_ttl_seconds == 120


async def test_an_unregistered_spiffe_id_is_unknown(registry):
    with pytest.raises(DomainError) as info:
        await registry.attest("spiffe://p32.test/agent/ghost", GOOD)
    assert info.value.code == "unknown_identity"


async def test_a_selector_mismatch_names_keys_but_never_values(registry):
    bad = dict(GOOD, image="evil:6.6")
    with pytest.raises(DomainError) as info:
        await registry.attest(RESEARCH, bad)
    assert info.value.code == "attestation_failed"
    assert info.value.detail == {"mismatched_selector_keys": ["image"]}
    assert "evil" not in json.dumps(info.value.detail)


async def test_missing_selectors_fail_attestation(registry):
    with pytest.raises(DomainError) as info:
        await registry.attest(RESEARCH, {})
    assert info.value.code == "attestation_failed"


def test_a_registry_outside_the_trust_domain_is_rejected(tmp_path):
    path = tmp_path / "r.json"
    path.write_text(json.dumps({"trust_domain": "other.test", "entries": []}))
    with pytest.raises(ValueError):
        SpiffeRegistrySource(path, "p32.test")


async def test_the_azure_source_is_a_documented_path_that_refuses_in_fixture_mode():
    with pytest.raises(DomainError) as info:
        await AzureManagedIdentitySource().attest(RESEARCH, GOOD)
    assert info.value.code == "source_unavailable"
