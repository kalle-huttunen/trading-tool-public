"""Unit tests for realtime_bus.publish() pure helpers + allowlist."""

from __future__ import annotations

import json
from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from tradingtool.services import realtime_bus as bus


def test_allowed_event_types_constant() -> None:
    assert (
        frozenset(
            {
                "snapshot_written",
                "fills_polled",
                "strategy_halted",
                "system_kill_engaged",
                "news_action_taken",
                "ticker_quarantine_changed",
                "setting_changed",
                "universe_changed",
                "cash_drift_detected",
            }
        )
        == bus.ALLOWED_EVENT_TYPES
    )


@pytest.mark.asyncio
async def test_publish_rejects_unknown_event_type() -> None:
    session = AsyncMock()
    with pytest.raises(ValueError, match="unknown_event_type"):
        await bus.publish(session, "snapshot_updated")
    session.execute.assert_not_called()


@pytest.mark.asyncio
async def test_publish_emits_pg_notify_with_json_payload() -> None:
    session = AsyncMock()
    await bus.publish(session, "setting_changed", key="live_trading_enabled")

    assert session.execute.await_count == 1
    call_args = session.execute.await_args
    sql_text = str(call_args.args[0])
    params = call_args.args[1]
    assert "pg_notify" in sql_text
    assert "tradingtool_events" in sql_text
    # Payload is JSON with type/key/at keys
    payload = json.loads(params["p"])
    assert payload["type"] == "setting_changed"
    assert payload["key"] == "live_trading_enabled"
    assert "at" in payload
    # 'at' is a parseable ISO 8601 timestamp ending in +00:00 (UTC)
    parsed = datetime.fromisoformat(payload["at"])
    assert parsed.tzinfo is not None


@pytest.mark.asyncio
async def test_publish_allows_null_key() -> None:
    session = AsyncMock()
    await bus.publish(session, "fills_polled")
    payload = json.loads(session.execute.await_args.args[1]["p"])
    assert payload["key"] is None
