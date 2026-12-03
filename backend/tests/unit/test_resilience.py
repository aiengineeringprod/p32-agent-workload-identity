import asyncio

import pytest

from app.downstream.resilience import run_read_with_retries, simulate_read_fault
from app.errors import DomainError


async def test_a_timed_out_first_attempt_is_retried_and_counted():
    retries = []

    async def op(attempt):
        await simulate_read_fault("timeout_once", attempt)
        return "ok"

    value, attempts = await run_read_with_retries(
        op, attempt_timeout_s=0.05, retries=2, deadline_s=1.0, on_retry=lambda: retries.append(1)
    )
    assert (value, attempts, len(retries)) == ("ok", 2, 1)


async def test_repeated_timeouts_end_in_a_retryable_dependency_timeout():
    async def op(attempt):
        await simulate_read_fault("timeout_always", attempt)

    with pytest.raises(DomainError) as info:
        await run_read_with_retries(op, attempt_timeout_s=0.02, retries=2, deadline_s=1.0)
    assert info.value.code == "dependency_timeout" and info.value.retryable


async def test_the_total_deadline_caps_the_retries():
    async def op(attempt):
        await asyncio.sleep(10)

    loop = asyncio.get_running_loop()
    start = loop.time()
    with pytest.raises(DomainError):
        await run_read_with_retries(op, attempt_timeout_s=0.2, retries=10, deadline_s=0.3)
    assert loop.time() - start < 1.0
