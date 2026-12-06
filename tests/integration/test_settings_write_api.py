"""Integration tests for the Settings write path API surface.

Covers:
- GET /settings — new writable + effective_source fields on every row
- POST /settings/{key} — happy paths, 400 not_writable, 422 validation,
  cap-down warning
- GET /settings/history — happy path + key filter + limit clamp

Uses the FastAPI test client + the shared db_session fixture.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import SystemSetting
from tradingtool.services import runtime_settings_service as svc

pytestmark = pytest.mark.integration


def _with(session: AsyncSession) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def _override() -> AsyncIterator[AsyncSession]:
        yield session

    return _override


async def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_get_settings_marks_writable_keys(db_session: AsyncSession) -> None:
    # Purge any rows that may exist in the test DB from migrations or
    # session-scoped fixtures so effective_source is reliably "env".
    # The delete is part of the test transaction and is rolled back by
    # conftest teardown.
    await db_session.execute(delete(SystemSetting))
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.get("/settings")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200
    body = resp.json()
    by_key = {v["key"]: v for v in body["values"]}

    # Writable keys
    assert by_key["live_trading_enabled"]["writable"] is True
    assert by_key["live_trading_enabled"]["effective_source"] == "env"
    assert by_key["system_max_live_strategies"]["writable"] is True
    assert by_key["system_max_live_strategies"]["effective_source"] == "env"

    # Non-writable spot check
    assert by_key["frontend_origin"]["writable"] is False
    assert by_key["frontend_origin"]["effective_source"] == "env"
    assert by_key["alpaca_api_key"]["writable"] is False
    assert by_key["alpaca_api_key"]["sensitive"] is True


async def test_get_settings_includes_updated_by_and_at_after_write(
    db_session: AsyncSession,
) -> None:
    await svc.set_setting(
        db_session,
        key="live_trading_enabled",
        value=True,
        changed_by="kalle",
        reason="enable for badge test",
    )
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.get("/settings")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    by_key = {v["key"]: v for v in resp.json()["values"]}
    live = by_key["live_trading_enabled"]
    assert live["updated_by"] == "kalle"
    assert live["updated_at"] is not None
    # Non-writable rows still have None for both
    fo = by_key["frontend_origin"]
    assert fo["updated_by"] is None
    assert fo["updated_at"] is None


async def test_get_settings_reflects_effective_value_after_db_write(
    db_session: AsyncSession,
) -> None:
    # Direct service write (the API POST is exercised in a later test).
    await svc.set_setting(
        db_session,
        key="system_max_live_strategies",
        value=7,
        changed_by="op",
        reason="integration test setup",
    )
    await db_session.flush()

    # Override the app's session dep so the request reads the same
    # in-transaction state as the write above (no commit needed).
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.get("/settings")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    by_key = {v["key"]: v for v in resp.json()["values"]}
    assert by_key["system_max_live_strategies"]["value"] == "7"
    assert by_key["system_max_live_strategies"]["effective_source"] == "system_settings"


# ---------------------------------------------------------------------------
# POST /settings/{key}
# ---------------------------------------------------------------------------


async def test_post_settings_live_trading_enabled_happy_path(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/live_trading_enabled",
                json={
                    "value": True,
                    "changed_by": "kalle",
                    "reason": "enabling for smoke test",
                },
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["setting"]["key"] == "live_trading_enabled"
    assert body["setting"]["value"] == "true"
    assert body["setting"]["effective_source"] == "system_settings"
    assert body["history_entry"]["new_value"] == {"enabled": True}
    assert body["history_entry"]["old_value"] is None
    assert body["history_entry"]["reason"] == "enabling for smoke test"
    assert body["warning"] is None


async def test_post_settings_max_live_strategies_happy_path(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/system_max_live_strategies",
                json={"value": 5, "changed_by": "kalle", "reason": "bump for promo"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200
    body = resp.json()
    assert body["setting"]["value"] == "5"
    assert body["history_entry"]["new_value"] == {"max": 5}


async def test_post_settings_rejects_unknown_key(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/frontend_origin",
                json={"value": "http://x", "changed_by": "op", "reason": "x"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 400
    assert resp.json()["detail"] == "not_writable"


async def test_post_settings_rejects_wrong_type_for_bool_key(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/live_trading_enabled",
                json={"value": 1, "changed_by": "op", "reason": "x"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 422


async def test_post_settings_rejects_wrong_type_for_int_key(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/system_max_live_strategies",
                json={"value": True, "changed_by": "op", "reason": "x"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 422


async def test_post_settings_rejects_zero_cap(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/system_max_live_strategies",
                json={"value": 0, "changed_by": "op", "reason": "x"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 422


async def test_post_settings_rejects_missing_reason(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/live_trading_enabled",
                json={"value": True, "changed_by": "op"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 422


async def test_post_settings_rejects_missing_changed_by(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/live_trading_enabled",
                json={"value": True, "reason": "x"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 422


async def test_post_settings_rejects_empty_reason(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/live_trading_enabled",
                json={"value": True, "changed_by": "op", "reason": ""},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 422


async def test_post_settings_rejects_oversized_reason(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/live_trading_enabled",
                json={"value": True, "changed_by": "op", "reason": "x" * 1025},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 422


async def test_post_settings_cap_down_below_live_count_returns_warning(
    db_session: AsyncSession,
) -> None:
    """If new cap < current live-strategy count, the response carries a
    warning. The cap change is still accepted (lowering is safe)."""
    from tradingtool.models import Strategy

    # Seed two live strategies. The model requires: name, markets.
    # mode, status, capital_allocated, capital_currency, config,
    # promotion_criteria all have server_default but we set mode explicitly.
    for name in ("live_a", "live_b"):
        db_session.add(
            Strategy(
                name=name,
                markets=["AAPL"],
                mode="live",
                status="enabled",
            )
        )
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.post(
                "/settings/system_max_live_strategies",
                json={"value": 1, "changed_by": "op", "reason": "tighten cap"},
            )
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200
    body = resp.json()
    assert body["setting"]["value"] == "1"
    assert body["warning"] is not None
    assert "2 live strategies" in body["warning"]
    assert "lowered cap to 1" in body["warning"].lower()


# ---------------------------------------------------------------------------
# GET /settings/history
# ---------------------------------------------------------------------------


async def test_get_settings_history_happy_path(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            await c.post(
                "/settings/live_trading_enabled",
                json={"value": True, "changed_by": "kalle", "reason": "first"},
            )
            await c.post(
                "/settings/live_trading_enabled",
                json={"value": False, "changed_by": "kalle", "reason": "second"},
            )
            resp = await c.get("/settings/history")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200
    entries = resp.json()["entries"]
    # Most-recent-first
    reasons = [e["reason"] for e in entries[:2]]
    assert reasons == ["second", "first"]


async def test_get_settings_history_key_filter(db_session: AsyncSession) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            await c.post(
                "/settings/live_trading_enabled",
                json={"value": True, "changed_by": "k", "reason": "bool change"},
            )
            await c.post(
                "/settings/system_max_live_strategies",
                json={"value": 4, "changed_by": "k", "reason": "int change"},
            )
            resp = await c.get("/settings/history", params={"key": "live_trading_enabled"})
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    entries = resp.json()["entries"]
    assert all(e["key"] == "live_trading_enabled" for e in entries)
    assert any(e["reason"] == "bool change" for e in entries)
    assert not any(e["reason"] == "int change" for e in entries)


async def test_get_settings_history_limit_clamped_at_200(
    db_session: AsyncSession,
) -> None:
    # Seed 210 history rows directly (faster than 210 POSTs) so the clamp
    # is observable: an unclamped limit=300 would return all 210, a clamped
    # one returns exactly 200.
    from datetime import UTC, datetime

    from tradingtool.models import SystemSettingHistory

    db_session.add_all(
        SystemSettingHistory(
            key="live_trading_enabled",
            old_value=None,
            new_value={"enabled": True},
            changed_by="seed",
            reason=f"clamp-seed-{i}",
            changed_at=datetime.now(UTC),
        )
        for i in range(210)
    )
    await db_session.flush()

    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            resp = await c.get("/settings/history", params={"limit": 300})
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    assert resp.status_code == 200
    entries = resp.json()["entries"]
    assert len(entries) == 200


async def test_get_settings_history_default_limit_is_50(
    db_session: AsyncSession,
) -> None:
    app.dependency_overrides[get_session_dep] = _with(db_session)
    try:
        async with await _client() as c:
            # Seed 60 entries to verify the default limit caps at 50.
            for i in range(60):
                await c.post(
                    "/settings/live_trading_enabled",
                    json={
                        "value": (i % 2 == 0),
                        "changed_by": "k",
                        "reason": f"seed-{i}",
                    },
                )
            resp = await c.get("/settings/history")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)
    entries = resp.json()["entries"]
    assert len(entries) == 50
