import pytest

from app.lifecycle import ALLOWED, ORDER, InvalidTransition, Stage, stage_at, transition


def test_happy_path_follows_the_five_stages_in_order():
    current = Stage.REQUESTED
    for target in (Stage.ATTESTED, Stage.ISSUED, Stage.USED, Stage.EXPIRED):
        current = transition(current, target)
    assert current is Stage.EXPIRED
    assert [s.value for s in ORDER] == ["requested", "attested", "issued", "used", "expired"]


def test_a_stage_cannot_be_skipped():
    with pytest.raises(InvalidTransition):
        transition(Stage.REQUESTED, Stage.ISSUED)
    with pytest.raises(InvalidTransition):
        transition(Stage.ATTESTED, Stage.USED)


def test_expired_and_denied_are_terminal():
    for terminal in (Stage.EXPIRED, Stage.DENIED):
        assert ALLOWED[terminal] == frozenset()
        with pytest.raises(InvalidTransition):
            transition(terminal, Stage.USED)


def test_denial_is_reachable_only_before_issuance():
    assert transition(Stage.REQUESTED, Stage.DENIED) is Stage.DENIED
    assert transition(Stage.ATTESTED, Stage.DENIED) is Stage.DENIED
    with pytest.raises(InvalidTransition):
        transition(Stage.ISSUED, Stage.DENIED)


def test_used_may_repeat_until_expiry():
    assert transition(Stage.USED, Stage.USED) is Stage.USED


def test_expiry_is_exact_at_the_boundary():
    assert stage_at(now=999, expires_at=1000, used=False) is Stage.ISSUED
    assert stage_at(now=1000, expires_at=1000, used=True) is Stage.EXPIRED
    assert stage_at(now=1001, expires_at=1000, used=False) is Stage.EXPIRED
    assert stage_at(now=10, expires_at=1000, used=True) is Stage.USED
