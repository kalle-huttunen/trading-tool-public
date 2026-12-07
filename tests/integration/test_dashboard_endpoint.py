"""End-to-end /dashboard/summary against a seeded DB."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.main import app
from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.models import Market as _MarketRow
from tradingtool.models import NewsEvent as _NewsRow
from tradingtool.models import Strategy as _StrategyRow


@pytest.mark.integration
async def test_dashboard_summary_aggregates_live_and_paper(
    db_session: AsyncSession,
) -> None:
    # The endpoint reads a 30-day window ending at datetime.now(UTC), so the
    # seed must sit relative to that clock. Should the request cross UTC
    # midnight, both rows stay inside the window and remain the latest two.
    today = datetime.now(UTC).date()
    yesterday = today - timedelta(days=1)

    db_session.add(
        _MarketRow(
            code="US",
            currency="USD",
            calendar="NYSE",
            timezone="America/New_York",
            broker_binding="alpaca",
        )
    )
    db_session.add(
        _StrategyRow(
            name="alpha",
            markets=["US"],
            mode="live",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="USD",
            config={},
            promotion_criteria={},
        )
    )
    db_session.add(
        _StrategyRow(
            name="alpha_paper_twin",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="USD",
            config={},
            promotion_criteria={},
        )
    )
    db_session.add(
        _StrategyRow(
            name="beta",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("5000"),
            capital_currency="USD",
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()

    for d, eq_live, eq_paper, pnl_live in [
        (yesterday, "10000", "5000", "0"),
        (today, "10500", "5300", "500"),
    ]:
        db_session.add(
            _SnapRow(
                strategy_name="alpha",
                market_code="US",
                mode="live",
                asof=d,
                equity=Decimal(eq_live),
                cash=Decimal("4100"),
                pnl_day=Decimal(pnl_live),
                pnl_cumulative=Decimal("0"),
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
        db_session.add(
            _SnapRow(
                strategy_name="alpha_paper_twin",
                market_code="US",
                mode="paper",
                asof=d,
                equity=Decimal("10480"),
                cash=Decimal("4080"),
                pnl_day=Decimal("0"),
                pnl_cumulative=Decimal("0"),
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
        db_session.add(
            _SnapRow(
                strategy_name="beta",
                market_code="US",
                mode="paper",
                asof=d,
                equity=Decimal(eq_paper),
                cash=Decimal("2200"),
                pnl_day=Decimal("0"),
                pnl_cumulative=Decimal("0"),
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
    await db_session.flush()

    # Seed a news halt event so the dashboard surfaces a news_action alert.
    db_session.add(
        _NewsRow(
            id=uuid4(),
            provider="alpaca",
            provider_event_id="dashboard-test-1",
            published_at=datetime(2026, 5, 17, 14, 0, tzinfo=UTC),
            received_at=datetime(2026, 5, 17, 15, 0, tzinfo=UTC),
            headline="Breaking: market jolt",
            summary="",
            url="https://example.com/news/dashboard-test-1",
            tickers=["SPY"],
            action_taken="halt",
            action_strategy="alpha",
            action_ticker="SPY",
            actioned_at=datetime.now(UTC),
        )
    )
    await db_session.flush()

    async def _override() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session_dep] = _override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/dashboard/summary", params={})
    finally:
        app.dependency_overrides.pop(get_session_dep, None)

    assert response.status_code == 200
    body = response.json()
    assert body["fx_converted"] is False
    assert body["currency"] == "USD"
    assert len(body["equity_curve"]) == 2
    assert len(body["strategies"]) == 3
    # _paper_twin shadow equity ($10,480) is excluded from aggregate paper totals.
    assert Decimal(body["totals"]["total_equity_live"]) == Decimal("10500")
    assert Decimal(body["totals"]["total_equity_paper"]) == Decimal("5300")
    assert Decimal(body["totals"]["pnl_today_live"]) == Decimal("500")
    assert Decimal(body["totals"]["total_cash_live"]) == Decimal("4100")
    assert Decimal(body["totals"]["total_cash_paper"]) == Decimal("2200")
    assert Decimal(body["totals"]["total_cash"]) == Decimal("6300")
    # Per-strategy cash flows from the same snapshot row that supplies equity.
    strategies_by_name = {s["name"]: s for s in body["strategies"]}
    assert strategies_by_name["alpha_paper_twin"]["is_paper_twin"] is True
    assert strategies_by_name["alpha"]["is_paper_twin"] is False
    for name, s in strategies_by_name.items():
        snap_cash = "4100" if name == "alpha" else "4080" if name == "alpha_paper_twin" else "2200"
        if s["equity"] is not None:
            assert s["cash"] is not None, f"{name} has equity but no cash"
            assert Decimal(s["cash"]) == Decimal(snap_cash)
    # Curve carries cash_live / cash_paper at every point.
    for pt in body["equity_curve"]:
        assert "cash_live" in pt
        assert "cash_paper" in pt
    # News-action alert must be present (seeded above).
    news_alerts = [a for a in body["alerts"] if a["kind"] == "news_action"]
    assert len(news_alerts) >= 1, body["alerts"]
    assert news_alerts[0]["strategy_name"] == "alpha"
    assert "Breaking: market jolt" in news_alerts[0]["detail"]


@pytest.mark.integration
async def test_dashboard_alert_aggregates_quarantines_per_strategy(
    db_session: AsyncSession,
) -> None:
    """Test that ticker_quarantined alerts aggregate by strategy."""
    from datetime import UTC, datetime, timedelta

    from tradingtool.models import Strategy
    from tradingtool.services.quarantine_service import quarantine_ticker

    s = Strategy(
        name="s_alert",
        markets=["US"],
        mode="paper",
        status="enabled",
        capital_allocated=Decimal("10000"),
        capital_currency="USD",
        config={},
        promotion_criteria={},
    )
    db_session.add(s)
    await db_session.flush()

    now = datetime.now(UTC)
    await quarantine_ticker(
        db_session,
        strategy_name="s_alert",
        ticker="TLT",
        expires_at=now + timedelta(hours=2),
        source="news",
        reason="x",
    )
    await quarantine_ticker(
        db_session,
        strategy_name="s_alert",
        ticker="IEF",
        expires_at=now + timedelta(hours=4),
        source="news",
        reason="y",
    )
    await db_session.flush()  # NOT commit() — see prompt header

    async def _override() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session_dep] = _override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/dashboard/summary")
    finally:
        app.dependency_overrides.pop(get_session_dep, None)

    assert response.status_code == 200
    alerts = response.json()["alerts"]
    matching = [
        a for a in alerts if a["kind"] == "ticker_quarantined" and a["strategy_name"] == "s_alert"
    ]
    assert len(matching) == 1
    assert "2 tickers quarantined" in matching[0]["title"]
    assert "TLT" in matching[0]["detail"]
    assert "IEF" in matching[0]["detail"]
