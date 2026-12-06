"""compute_drift — signal + fill + PnL divergence."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import (
    DailySnapshot,
    Fill,
    Market,
    Order,
    Strategy,
)
from tradingtool.models import Signal as SignalRow
from tradingtool.services.drift_monitor import DriftReport, compute_drift


async def _seed_pair(db_session: AsyncSession) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    db_session.add(
        Strategy(
            name="x",
            markets=["US"],
            mode="live",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    db_session.add(
        Strategy(
            name="x_paper_twin",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()


@pytest.mark.integration
async def test_compute_drift_with_identical_signals_and_fills(
    db_session: AsyncSession,
) -> None:
    await _seed_pair(db_session)
    asof = date(2025, 7, 4)
    for name, mode in [("x", "live"), ("x_paper_twin", "paper")]:
        db_session.add(
            SignalRow(
                strategy_name=name,
                market_code="US",
                mode=mode,
                asof=asof,
                signal_type="target_weight",
                ticker="SPY",
                target=Decimal("0.5"),
                raw={"kind": "target_weight", "ticker": "SPY", "weight": 0.5},
            )
        )
        order = Order(
            strategy_name=name,
            market_code="US",
            mode=mode,
            broker_order_id=f"{name}-1",
            ticker="SPY",
            side="buy",
            qty=Decimal("10"),
            order_type="market",
            status="filled",
            submitted_at=datetime(2025, 7, 4, 13, 30, tzinfo=UTC),
            filled_at=datetime(2025, 7, 4, 13, 30, 5, tzinfo=UTC),
        )
        db_session.add(order)
        await db_session.flush()
        db_session.add(
            Fill(
                order_id=order.id,
                qty=Decimal("10"),
                price=Decimal("500"),
                fee=Decimal("0"),
                currency="USD",
                filled_at=datetime(2025, 7, 4, 13, 30, 5, tzinfo=UTC),
            )
        )
        db_session.add(
            DailySnapshot(
                strategy_name=name,
                market_code="US",
                mode=mode,
                asof=asof,
                equity=Decimal("10100"),
                cash=Decimal("5000"),
                pnl_day=Decimal("100"),
                pnl_cumulative=Decimal("100"),
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
    await db_session.flush()

    report = await compute_drift(session=db_session, live_strategy_name="x")
    assert isinstance(report, DriftReport)
    assert report.signal_match_pct == 1.0
    assert report.max_fill_price_diff_bps == 0.0
    assert report.pnl_gap_pct == 0.0


@pytest.mark.integration
async def test_compute_drift_with_divergent_signal(db_session: AsyncSession) -> None:
    await _seed_pair(db_session)
    asof = date(2025, 7, 4)
    db_session.add(
        SignalRow(
            strategy_name="x",
            market_code="US",
            mode="live",
            asof=asof,
            signal_type="target_weight",
            ticker="SPY",
            target=Decimal("0.5"),
            raw={"kind": "target_weight", "ticker": "SPY", "weight": 0.5},
        )
    )
    db_session.add(
        SignalRow(
            strategy_name="x_paper_twin",
            market_code="US",
            mode="paper",
            asof=asof,
            signal_type="target_weight",
            ticker="QQQ",
            target=Decimal("0.5"),
            raw={"kind": "target_weight", "ticker": "QQQ", "weight": 0.5},
        )
    )
    await db_session.flush()

    report = await compute_drift(session=db_session, live_strategy_name="x")
    assert report.signal_match_pct == 0.0


@pytest.mark.integration
async def test_compute_drift_fill_price_diff_in_bps(db_session: AsyncSession) -> None:
    await _seed_pair(db_session)
    for name, mode, fill_price in [
        ("x", "live", Decimal("500")),
        ("x_paper_twin", "paper", Decimal("502")),
    ]:
        order = Order(
            strategy_name=name,
            market_code="US",
            mode=mode,
            broker_order_id=f"{name}-1",
            ticker="SPY",
            side="buy",
            qty=Decimal("10"),
            order_type="market",
            status="filled",
            submitted_at=datetime(2025, 7, 4, 13, 30, tzinfo=UTC),
            filled_at=datetime(2025, 7, 4, 13, 30, 5, tzinfo=UTC),
        )
        db_session.add(order)
        await db_session.flush()
        db_session.add(
            Fill(
                order_id=order.id,
                qty=Decimal("10"),
                price=fill_price,
                fee=Decimal("0"),
                currency="USD",
                filled_at=datetime(2025, 7, 4, 13, 30, 5, tzinfo=UTC),
            )
        )
    await db_session.flush()

    report = await compute_drift(session=db_session, live_strategy_name="x")
    assert 39 < report.max_fill_price_diff_bps < 41


@pytest.mark.integration
async def test_compute_drift_pnl_gap(db_session: AsyncSession) -> None:
    await _seed_pair(db_session)
    asof = date(2025, 7, 4)
    for name, mode, cumulative in [
        ("x", "live", Decimal("100")),
        ("x_paper_twin", "paper", Decimal("110")),
    ]:
        for i in range(30):
            db_session.add(
                DailySnapshot(
                    strategy_name=name,
                    market_code="US",
                    mode=mode,
                    asof=asof - timedelta(days=29 - i),
                    equity=Decimal("10000") + cumulative * Decimal(i) / Decimal(29),
                    cash=Decimal("0"),
                    pnl_day=Decimal("0"),
                    pnl_cumulative=cumulative * Decimal(i) / Decimal(29),
                    drawdown=Decimal("0"),
                    positions_snapshot={},
                )
            )
    await db_session.flush()

    report = await compute_drift(session=db_session, live_strategy_name="x", asof=asof)
    assert -0.10 < report.pnl_gap_pct < -0.08
