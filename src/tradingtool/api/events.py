"""GET /events — Server-Sent Events realtime stream.

Single endpoint; clients receive all events and route locally. See
docs/cards/realtime-bus.md for the event taxonomy + frontend handler map.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncGenerator, AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from tradingtool.services import realtime_bus

router = APIRouter(tags=["realtime"])

_KEEPALIVE_INTERVAL_SECONDS = 15.0


@router.get("/events")
async def events_stream(request: Request) -> StreamingResponse:
    async def gen() -> AsyncIterator[bytes]:
        # Tell the browser EventSource to retry every 5s on disconnect.
        yield b"retry: 5000\n\n"
        # listen_loop() is typed as AsyncIterator but is actually an
        # AsyncGenerator (it has a finally block with aclose logic).
        listener: AsyncGenerator[str, None] = realtime_bus.listen_loop()  # type: ignore[assignment]

        # Keep a single long-running anext task. On keepalive timeout, the
        # task remains pending and we just emit a comment line; only when
        # the task actually completes do we consume its result and start a
        # fresh anext. This is critical: cancelling the anext propagates into
        # the listen_loop generator and closes its asyncpg connection.
        anext_task: asyncio.Task[str] = asyncio.ensure_future(anext(listener))
        try:
            while True:
                if await request.is_disconnected():
                    break
                keepalive_timer: asyncio.Task[None] = asyncio.ensure_future(
                    asyncio.sleep(_KEEPALIVE_INTERVAL_SECONDS)
                )
                done, _pending = await asyncio.wait(
                    {anext_task, keepalive_timer},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if anext_task in done:
                    # Data ready — cancel the keepalive timer (it's safe to
                    # cancel a sleep), consume the result, start a fresh anext.
                    keepalive_timer.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await keepalive_timer
                    exc = anext_task.exception()
                    if exc is not None:
                        if isinstance(exc, StopAsyncIteration):
                            # Listener exhausted (shouldn't happen in normal
                            # operation; treat as clean disconnect).
                            break
                        raise exc
                    payload = anext_task.result()
                    yield f"data: {payload}\n\n".encode()
                    anext_task = asyncio.ensure_future(anext(listener))
                else:
                    # Keepalive fired — emit the comment line. anext_task is
                    # still pending; do NOT cancel it (cancellation would
                    # close the listen_loop generator's asyncpg connection
                    # and we'd lose all future events on this connection).
                    yield b": keepalive\n\n"
        finally:
            # Clean up the pending anext task. Cancelling it WILL close the
            # underlying listen_loop generator, which is what we want on
            # final teardown.
            if not anext_task.done():
                anext_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration, Exception):
                    await anext_task
            await listener.aclose()

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disables nginx/cloudflare SSE buffering
            "Connection": "keep-alive",
        },
    )
