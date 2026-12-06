"""Integration tests for GET /events SSE endpoint."""

from __future__ import annotations

import asyncio
import contextlib
import json

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.main import app
from tradingtool.services import realtime_bus as bus
from tradingtool.settings import get_settings

pytestmark = pytest.mark.integration


class _SSEClient:
    """Minimal in-process SSE client: drives the ASGI app directly.

    httpx's ASGITransport buffers the whole response before returning, which
    makes it unsuitable for streaming endpoints. This class drives the ASGI
    interface directly, running the app in a background task and exposing a
    queue of raw chunks that the test can consume.
    """

    def __init__(self, asgi_app, path: str = "/events") -> None:
        self._app = asgi_app
        self._path = path
        self._queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self.status_code: int | None = None
        self.headers: dict[str, str] = {}
        self._started = asyncio.Event()

    async def __aenter__(self) -> _SSEClient:
        self._task = asyncio.create_task(self._run())
        await self._started.wait()
        return self

    async def __aexit__(self, *exc_info) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task

    async def _run(self) -> None:
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "headers": [],
            "scheme": "http",
            "path": self._path,
            "raw_path": self._path.encode(),
            "query_string": b"",
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 123),
            "root_path": "",
        }

        disconnect = asyncio.Event()

        async def receive() -> dict:
            # Signal disconnect once the task is cancelled so the endpoint
            # detects it via request.is_disconnected().
            await disconnect.wait()
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            if message["type"] == "http.response.start":
                self.status_code = message["status"]
                self.headers = {k.decode(): v.decode() for k, v in message.get("headers", [])}
                self._started.set()
            elif message["type"] == "http.response.body":
                body = message.get("body", b"")
                if body:
                    await self._queue.put(body)
                if not message.get("more_body", False):
                    await self._queue.put(None)  # sentinel

        try:
            await self._app(scope, receive, send)
        except asyncio.CancelledError:
            disconnect.set()
        finally:
            self._started.set()  # unblock __aenter__ if app failed early

    async def aiter_bytes(self):
        """Yield raw byte chunks from the SSE stream."""
        while True:
            chunk = await self._queue.get()
            if chunk is None:
                break
            yield chunk


async def _read_one_sse_event(chunks_aiter) -> dict:
    """Read raw SSE chunks until we find a `data:` line; return parsed JSON."""
    buf = b""
    async for chunk in chunks_aiter:
        buf += chunk
        while b"\n\n" in buf:
            frame, buf = buf.split(b"\n\n", 1)
            for line in frame.split(b"\n"):
                if line.startswith(b"data: "):
                    return json.loads(line[len(b"data: ") :].decode())
            # ignore comments (`: keepalive`) + retry directives
    raise RuntimeError("stream ended without an event")


@pytest.mark.asyncio
async def test_sse_endpoint_delivers_published_event(
    db_session: AsyncSession,
) -> None:
    # The endpoint's listener and db_session both connect to the test DB
    # because the integration conftest redirects Settings.postgres_db.
    async with _SSEClient(app, path="/events") as sse:
        assert sse.status_code == 200
        assert sse.headers.get("content-type", "").startswith("text/event-stream")

        # Give the endpoint time to attach its LISTEN before we NOTIFY.
        await asyncio.sleep(0.3)

        await bus.publish(db_session, "setting_changed", key="live_trading_enabled")
        await db_session.commit()

        event = await asyncio.wait_for(
            _read_one_sse_event(sse.aiter_bytes()),
            timeout=3.0,
        )

    assert event["type"] == "setting_changed"
    assert event["key"] == "live_trading_enabled"


@pytest.mark.asyncio
async def test_sse_endpoint_keeps_delivering_after_keepalive(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A connection that has emitted a keepalive should still deliver later events.

    Regression test for the bug where cancelling the keepalive timeout
    propagated into the listen_loop generator and closed the asyncpg
    connection — causing the next event to never arrive.
    """
    # NOTE: the keepalive interval is 15s. To keep this test fast, this test
    # patches the constant to 1s so we can verify "events still flow after
    # keepalive fires" within a few seconds instead of >30.
    from tradingtool.api import events as events_mod

    monkeypatch.setattr(events_mod, "_KEEPALIVE_INTERVAL_SECONDS", 1.0)

    # Give the endpoint time to attach its LISTEN before we trigger keepalive.
    async with _SSEClient(app, path="/events") as sse:
        assert sse.status_code == 200

        # Wait long enough that >=1 keepalive will have fired.
        await asyncio.sleep(1.5)

        # Now publish + commit. With the bug, the listen_loop generator was
        # closed by the keepalive's cancel and this event never arrives.
        await bus.publish(db_session, "fills_polled")
        await db_session.commit()

        event = await asyncio.wait_for(
            _read_one_sse_event(sse.aiter_bytes()),
            timeout=3.0,
        )

    assert event["type"] == "fills_polled"


@pytest.mark.asyncio
async def test_sse_endpoint_delivers_event_to_multiple_subscribers(
    db_session: AsyncSession,
) -> None:
    """Two concurrent SSE clients both receive a single published event."""
    async with (
        _SSEClient(app, path="/events") as sse_a,
        _SSEClient(app, path="/events") as sse_b,
    ):
        assert sse_a.status_code == 200
        assert sse_b.status_code == 200

        # Both subscribers must finish LISTEN before publish.
        await asyncio.sleep(0.4)

        await bus.publish(db_session, "system_kill_engaged")
        await db_session.commit()

        event_a = await asyncio.wait_for(
            _read_one_sse_event(sse_a.aiter_bytes()),
            timeout=3.0,
        )
        event_b = await asyncio.wait_for(
            _read_one_sse_event(sse_b.aiter_bytes()),
            timeout=3.0,
        )

    assert event_a["type"] == "system_kill_engaged"
    assert event_b["type"] == "system_kill_engaged"


@pytest.mark.asyncio
async def test_sse_endpoint_releases_listener_on_client_disconnect() -> None:
    """Closing the SSE client should let the endpoint's listen_loop clean up.

    Proof: after a client connects + disconnects, a fresh listener should
    still receive events (verifies the previous connection didn't leak or
    poison anything).
    """
    # Connect + disconnect.
    async with _SSEClient(app, path="/events") as sse:
        assert sse.status_code == 200
        await asyncio.sleep(0.3)
    # Stream is now closed; the endpoint's finally block should have run.

    # A fresh listener should still receive events — proves the previous
    # connection didn't leave any LISTEN ghost state.
    listener = bus.listen_loop()
    listener_task = asyncio.create_task(listener.__anext__())
    await asyncio.sleep(0.2)

    # Use a direct asyncpg connection to the test DB for publish — Settings
    # already points at it because of the integration conftest redirect.
    import asyncpg as _asyncpg

    s = get_settings()
    pub_conn = await _asyncpg.connect(
        host=s.postgres_host,
        port=s.postgres_port,
        user=s.postgres_user,
        password=s.postgres_password,
        database=s.postgres_db,
    )
    try:
        import json as _json

        payload_str = _json.dumps(
            {"type": "fills_polled", "key": None, "at": "2026-01-01T00:00:00+00:00"}
        )
        await pub_conn.execute("SELECT pg_notify('tradingtool_events', $1)", payload_str)
    finally:
        await pub_conn.close()

    try:
        payload = await asyncio.wait_for(listener_task, timeout=3.0)
        assert json.loads(payload)["type"] == "fills_polled"
    finally:
        await listener.aclose()
