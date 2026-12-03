"""Shared fixtures. DB tests need TEST_DATABASE_URL naming a database whose name contains p32_test.

Without it, DB-backed tests are skipped and the unit tests still run. The app runs its lifespan in a task, as
uvicorn does, so the schema is created and the tracer and redaction filter are installed before a request.
"""

import asyncio
import os

import httpx
import pytest
import sqlalchemy
from sqlalchemy.ext.asyncio import create_async_engine

from app.main import create_app
from tests.support import FakeClock, make_settings


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.getenv("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; DB tests skipped")
    if "p32_test" not in url:
        raise RuntimeError("TEST_DATABASE_URL must name a database containing p32_test")
    return url


async def reset_database(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(
            sqlalchemy.text("DROP TABLE IF EXISTS audit_events, idempotency_records, issued_tokens CASCADE")
        )
    await engine.dispose()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def settings_overrides() -> dict:
    return {}


@pytest.fixture
async def app(db_url, clock, settings_overrides):
    await reset_database(db_url)
    application = create_app(make_settings(db_url, **settings_overrides), clock=clock)
    started = asyncio.Event()
    stop = asyncio.Event()

    async def run_lifespan():
        async with application.router.lifespan_context(application):
            started.set()
            await stop.wait()

    task = asyncio.create_task(run_lifespan())
    waiter = asyncio.create_task(started.wait())
    await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
    waiter.cancel()
    if task.done():
        task.result()
    yield application
    stop.set()
    await task


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
