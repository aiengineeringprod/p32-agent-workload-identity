"""The token lifecycle as an explicit state machine: request -> attest -> issue -> use -> expire.

Denied is reachable from request and attest. Expired is terminal. A token can be used many times until it
expires, so used may loop to itself. Invalid transitions raise, and the broker never skips a stage.
"""

from enum import StrEnum


class Stage(StrEnum):
    REQUESTED = "requested"
    ATTESTED = "attested"
    ISSUED = "issued"
    USED = "used"
    EXPIRED = "expired"
    DENIED = "denied"


ORDER = (Stage.REQUESTED, Stage.ATTESTED, Stage.ISSUED, Stage.USED, Stage.EXPIRED)
ALLOWED: dict[Stage, frozenset[Stage]] = {
    Stage.REQUESTED: frozenset({Stage.ATTESTED, Stage.DENIED}),
    Stage.ATTESTED: frozenset({Stage.ISSUED, Stage.DENIED}),
    Stage.ISSUED: frozenset({Stage.USED, Stage.EXPIRED}),
    Stage.USED: frozenset({Stage.USED, Stage.EXPIRED}),
    Stage.EXPIRED: frozenset(),
    Stage.DENIED: frozenset(),
}


class InvalidTransition(Exception):
    pass


def transition(current: Stage, target: Stage) -> Stage:
    if target not in ALLOWED[current]:
        raise InvalidTransition(f"{current.value} -> {target.value} is not allowed")
    return target


def stage_at(now: int, expires_at: int, used: bool) -> Stage:
    """Where a token sits at a given instant. Expiry is exact: now >= exp means expired."""
    if now >= expires_at:
        return Stage.EXPIRED
    return Stage.USED if used else Stage.ISSUED
