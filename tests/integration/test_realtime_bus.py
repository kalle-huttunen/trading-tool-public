"""Integration tests for realtime_bus — publish/listen roundtrip vs real Postgres."""

from __future__ import annotations

import asyncio
import contextlib
import json

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.services import realtime_bus as bus

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_listen_loop_yields_published_event(
    db_session: AsyncSession,
) -> None:
    """A publish() + commit on one connection delivers a payload on a listener."""
    listener = bus.listen_loop()
    # Prime the listener (registers LISTEN before publish)
    listener_task = asyncio.create_task(listener.__anext__())
    # Brief sleep so the listener actually connects + LISTENs before we NOTIFY
    await asyncio.sleep(0.2)

    await bus.publish(db_session, "setting_changed", key="live_trading_enabled")
    await db_session.commit()

    try:
        payload = await asyncio.wait_for(listener_task, timeout=2.0)
    finally:
        await listener.aclose()

    parsed = json.loads(payload)
    assert parsed["type"] == "setting_changed"
    assert parsed["key"] == "live_trading_enabled"


@pytest.mark.asyncio
async def test_listen_loop_does_not_receive_uncommitted_events(
    db_session: AsyncSession,
) -> None:
    """publish() without commit emits nothing — NOTIFY is transactional."""
    listener = bus.listen_loop()
    listener_task = asyncio.create_task(listener.__anext__())
    await asyncio.sleep(0.2)

    await bus.publish(db_session, "fills_polled")
    # Intentionally no commit; the db_session fixture rolls back on teardown

    try:
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.shield(listener_task), timeout=1.0)
    finally:
        listener_task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await listener_task
        await listener.aclose()
