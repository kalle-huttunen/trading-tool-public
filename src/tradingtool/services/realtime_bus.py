"""Realtime bus — postgres LISTEN/NOTIFY based hint events for the UI.

Publishers call `publish(session, event_type, key=...)` inside their existing
transactions. Postgres NOTIFY is transactional: events fire only on COMMIT.
A rolled-back transaction emits no event.

Events are hints only — no data, just `{type, key, at}`. Subscribers refetch
via existing API endpoints; SSE never carries response payloads.

The `listen_loop()` helper (added in Task 2) is the consumer side, used by
the SSE endpoint in api/events.py.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.settings import get_settings

ALLOWED_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "snapshot_written",
        "fills_polled",
        "strategy_halted",
        "system_kill_engaged",
        "news_action_taken",  # deprecated; remove after one release cycle
        "ticker_quarantine_changed",  # per-ticker quarantine (v2 news layer)
        "setting_changed",
        "universe_changed",
        "cash_drift_detected",
    }
)

_NOTIFY_CHANNEL = "tradingtool_events"


async def publish(
    session: AsyncSession,
    event_type: str,
    *,
    key: str | None = None,
) -> None:
    """Fire a hint event on commit. Transactional — rolls back with the caller.

    Payload shape: `{"type": event_type, "key": key, "at": "<iso8601-utc>"}`.
    """
    if event_type not in ALLOWED_EVENT_TYPES:
        raise ValueError(f"unknown_event_type: {event_type}")
    payload = json.dumps(
        {
            "type": event_type,
            "key": key,
            "at": datetime.now(UTC).isoformat(),
        }
    )
    await session.execute(
        text(f"SELECT pg_notify('{_NOTIFY_CHANNEL}', :p)"),
        {"p": payload},
    )


async def listen_loop() -> AsyncIterator[str]:
    """Open a dedicated asyncpg connection, LISTEN, yield payloads as they arrive.

    Used only by the SSE endpoint (api/events.py). Each subscriber gets its own
    connection: LISTEN is session-scoped in postgres and can't be returned to
    a pool. Counts against postgres max_connections.

    Integration tests reach the test DB by way of the integration conftest's
    `_apply_migrations` fixture, which sets `Settings.postgres_db` to the test
    DB name for the entire test session. That way this function reads the
    test DB out of `get_settings()` without a per-call escape hatch.
    """
    s = get_settings()
    conn = await asyncpg.connect(
        host=s.postgres_host,
        port=s.postgres_port,
        user=s.postgres_user,
        password=s.postgres_password,
        database=s.postgres_db,
    )
    queue: asyncio.Queue[str] = asyncio.Queue()

    def _on_notify(_conn: object, _pid: int, _channel: str, payload: str) -> None:
        queue.put_nowait(payload)

    await conn.add_listener(_NOTIFY_CHANNEL, _on_notify)
    try:
        while True:
            yield await queue.get()
    finally:
        with contextlib.suppress(Exception):
            await conn.remove_listener(_NOTIFY_CHANNEL, _on_notify)
        await conn.close()
