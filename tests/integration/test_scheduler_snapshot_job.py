"""eod_snapshot_job — write daily_snapshots + auto-halt on daily-loss-cap."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import (
    DailySnapshot,
    Market,
    MarketDataDaily,
    Strategy,
)
from tradingtool.models import (
    Position as PositionRow,
)
from tradingtool.services.scheduler.jobs.snapshot import eod_snapshot_job


async def _seed(
    db_session: AsyncSession,
    *,
    spy_close_today: Decimal = Decimal("510"),
    prior_equity: Decimal | None = None,
    cash_balance: Decimal = Decimal("5000"),
) -> None:
    """One strategy holding 10 SPY @ cost 500. Today's close = $510 → +$100 PnL.

    cash_balance defaults to 5000 = capital_allocated(10000) - cost_basis(10*500).
    Tests that care about cash/equity must pass the correct ledger value explicitly.
    """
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
            name="test_strategy",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="EUR",
            cash_balance=cash_balance,
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()
    db_session.add(
        PositionRow(
            strategy_name="test_strategy",
            market_code="US",
            mode="paper",
            ticker="SPY",
            qty=Decimal("10"),
            avg_cost=Decimal("500"),
            currency="USD",
        )
    )
    db_session.add(
        MarketDataDaily(
            market_code="US",
            ticker="SPY",
            asof=date(2025, 7, 4),
            open=Decimal("500"),
            high=spy_close_today * Decimal("1.001"),
            low=spy_close_today * Decimal("0.999"),
            close=spy_close_today,
            volume=1_000_000,
        )
    )
    if prior_equity is not None:
        db_session.add(
            DailySnapshot(
                strategy_name="test_strategy",
                market_code="US",
                mode="paper",
                asof=date(2025, 7, 3),
                equity=prior_equity,
                cash=Decimal("0"),
                pnl_day=Decimal("0"),
                pnl_cumulative=Decimal("0"),
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
    await db_session.flush()


@pytest.mark.integration
async def test_snapshot_writes_row_with_equity(db_session: AsyncSession) -> None:
    """Holdings 10 SPY @ avg_cost 500; close 510 → equity = cash + 10*510."""
    await _seed(db_session)
    await eod_snapshot_job(
        market_code="US",
        asof=date(2025, 7, 4),
        session=db_session,
    )
    await db_session.flush()

    row = (
        await db_session.execute(
            select(DailySnapshot).where(DailySnapshot.strategy_name == "test_strategy")
        )
    ).scalar_one()
    # equity = cash_balance (ledger) + mark_to_market
    #        = 5000 + (10*510) = 10100
    assert row.equity == Decimal("10100.0000")
    assert row.asof == date(2025, 7, 4)
    assert "SPY" in row.positions_snapshot


@pytest.mark.integration
async def test_snapshot_does_not_halt_under_loss_cap(db_session: AsyncSession) -> None:
    """A 1% daily loss is under the 3% default cap → no halt.

    cash_balance=5000 = capital(10000) - cost_basis(10*500).
    Equity = 5000 + 10*490 = 9900. pnl_day = 9900 - 10000 = -100 (1% < 3% cap).
    """
    await _seed(
        db_session,
        spy_close_today=Decimal("490"),
        prior_equity=Decimal("10000"),
        cash_balance=Decimal("5000"),
    )
    await eod_snapshot_job(
        market_code="US",
        asof=date(2025, 7, 4),
        session=db_session,
    )
    await db_session.flush()
    db_session.expire_all()
    strategy = (
        await db_session.execute(select(Strategy).where(Strategy.name == "test_strategy"))
    ).scalar_one()
    assert strategy.status == "enabled"


@pytest.mark.integration
async def test_snapshot_halts_on_daily_loss_cap_breach(db_session: AsyncSession) -> None:
    """A 5% daily loss > 3% default cap → flip strategy.status to 'halted'.

    Note: this test relies on a registered strategy class with default
    RiskConfig (max_daily_loss_pct=0.03). dual_momentum_weekly is registered
    and has the default 0.03 cap via its risk = RiskConfig(...) declaration."""
    # Use dual_momentum_weekly so the strategy class exists in the registry.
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
            name="dual_momentum_weekly",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="EUR",
            # cash_balance=5000 = capital(10000) - cost_basis(10*500).
            # Equity = 5000 + 10*450 = 9500. pnl_day = 9500 - 10000 = -500 (5% > 3% cap).
            cash_balance=Decimal("5000"),
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()
    db_session.add(
        PositionRow(
            strategy_name="dual_momentum_weekly",
            market_code="US",
            mode="paper",
            ticker="SPY",
            qty=Decimal("10"),
            avg_cost=Decimal("500"),
            currency="USD",
        )
    )
    db_session.add(
        MarketDataDaily(
            market_code="US",
            ticker="SPY",
            asof=date(2025, 7, 4),
            open=Decimal("500"),
            high=Decimal("500"),
            low=Decimal("449"),
            close=Decimal("450"),
            volume=1_000_000,
        )
    )
    db_session.add(
        DailySnapshot(
            strategy_name="dual_momentum_weekly",
            market_code="US",
            mode="paper",
            asof=date(2025, 7, 3),
            equity=Decimal("10000"),
            cash=Decimal("0"),
            pnl_day=Decimal("0"),
            pnl_cumulative=Decimal("0"),
            drawdown=Decimal("0"),
            positions_snapshot={},
        )
    )
    await db_session.flush()

    await eod_snapshot_job(
        market_code="US",
        asof=date(2025, 7, 4),
        session=db_session,
    )
    await db_session.flush()
    db_session.expire_all()
    strategy = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert strategy.status == "halted"


@pytest.mark.integration
async def test_snapshot_idempotent_on_replay(db_session: AsyncSession) -> None:
    """Running twice for the same asof updates the existing row, not double-inserts."""
    await _seed(db_session)
    await eod_snapshot_job(
        market_code="US",
        asof=date(2025, 7, 4),
        session=db_session,
    )
    await eod_snapshot_job(
        market_code="US",
        asof=date(2025, 7, 4),
        session=db_session,
    )
    await db_session.flush()
    rows = (
        (
            await db_session.execute(
                select(DailySnapshot).where(DailySnapshot.strategy_name == "test_strategy")
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1


@pytest.mark.integration
async def test_snapshot_uses_ledger_cash_not_derived(
    db_session: AsyncSession,
) -> None:
    """When ledger cash diverges from capital - cost_basis, the snapshot
    must use the ledger value (the real cash, after fees and realized P&L)."""
    # Strategy: capital_allocated=10000 but cash_balance=9450
    # (simulating $550 of accumulated fees + realized P&L since onboarding).
    # Position: 10 shares @ avg_cost 50 = 500 cost basis, last_price 60.
    # Expected:
    #   cash (from ledger)    = 9450
    #   mark_to_market        = 600 (10 * 60)
    #   equity                = 9450 + 600 = 10050
    # If snapshot used the derived formula it'd write:
    #   cash = 10000 - 500 = 9500  (WRONG)
    #   equity = 9500 + 600 = 10100  (WRONG)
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
            name="ledger_cash_strategy",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("10000"),
            capital_currency="USD",
            cash_balance=Decimal("9450"),
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()
    db_session.add(
        PositionRow(
            strategy_name="ledger_cash_strategy",
            market_code="US",
            mode="paper",
            ticker="AAPL",
            qty=Decimal("10"),
            avg_cost=Decimal("50"),
            currency="USD",
        )
    )
    db_session.add(
        MarketDataDaily(
            market_code="US",
            ticker="AAPL",
            asof=date(2025, 7, 4),
            open=Decimal("55"),
            high=Decimal("62"),
            low=Decimal("54"),
            close=Decimal("60"),
            volume=500_000,
        )
    )
    await db_session.flush()

    await eod_snapshot_job(
        market_code="US",
        asof=date(2025, 7, 4),
        session=db_session,
    )
    await db_session.flush()

    row = (
        await db_session.execute(
            select(DailySnapshot).where(DailySnapshot.strategy_name == "ledger_cash_strategy")
        )
    ).scalar_one()
    assert row.cash == Decimal("9450"), f"expected ledger cash 9450, got {row.cash}"
    assert row.equity == Decimal("10050"), f"expected equity 10050, got {row.equity}"
