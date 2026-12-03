"""Timeouts, bounded retries and the fault used to demonstrate them.

Reads may be repeated: each attempt has its own timeout, and the whole call is capped by one deadline.
Writes are never retried here. A timed-out write is reported as an unknown remote outcome by the tool.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from ..errors import DomainError

T = TypeVar("T")
# A simulated hang. The attempt timeout cancels it, so the sleep never completes in practice.
HANG_SECONDS = 10.0


async def run_read_with_retries(
    operation: Callable[[int], Awaitable[T]],
    *,
    attempt_timeout_s: float,
    retries: int,
    deadline_s: float,
    on_retry: Callable[[], Any] | None = None,
) -> tuple[T, int]:
    loop = asyncio.get_running_loop()
    end = loop.time() + deadline_s
    attempts = 0
    for attempt in range(1, retries + 2):
        remaining = end - loop.time()
        if remaining <= 0:
            break
        attempts = attempt
        try:
            value = await asyncio.wait_for(operation(attempt), timeout=min(attempt_timeout_s, remaining))
            return value, attempts
        except TimeoutError:
            if attempt <= retries and on_retry is not None:
                on_retry()
    raise DomainError(
        "dependency_timeout", f"The downstream read did not complete after {attempts} attempt(s). Safe to retry later."
    )


async def simulate_read_fault(fault: str, attempt: int) -> None:
    """timeout_once hangs the first attempt only. timeout_always hangs every attempt."""
    if fault == "timeout_always" or (fault == "timeout_once" and attempt == 1):
        await asyncio.sleep(HANG_SECONDS)
