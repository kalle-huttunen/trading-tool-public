"""save_backtest_result → backtest_runs round-trip."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import BacktestRun
from tradingtool.services.backtest.persistence import save_backtest_result
from tradingtool.services.backtest.result import (
    BacktestResult,
    BacktestSummary,
    EquityPoint,
    Trade,
)


def _make_result(*, strategy_name: str = "test_strategy") -> BacktestResult:
    return BacktestResult(
        strategy_name=strategy_name,
        start=date(2025, 1, 1),
        end=date(2025, 6, 30),
        initial_equity=Decimal("10000"),
        slippage_bps=5.0,
        commission_per_share=Decimal("0"),
        config_hash="abc123",
        equity_curve=[
            EquityPoint(
                asof=date(2025, 1, 3),
                equity=Decimal("10000"),
                cash=Decimal("10000"),
                pnl_day=Decimal("0"),
                pnl_cum=Decimal("0"),
                drawdown=0.0,
            ),
            EquityPoint(
                asof=date(2025, 1, 6),
                equity=Decimal("10100"),
                cash=Decimal("5000"),
                pnl_day=Decimal("100"),
                pnl_cum=Decimal("100"),
                drawdown=0.0,
            ),
        ],
        trades=[
            Trade(
                ticker="SPY",
                entry_date=date(2025, 1, 6),
                entry_price=Decimal("500"),
                qty=Decimal("10"),
                side="long",
                exit_date=None,
                exit_price=None,
                pnl=None,
                fees=Decimal("0"),
            )
        ],
        summary=BacktestSummary(
            initial_equity=Decimal("10000"),
            final_equity=Decimal("10100"),
            total_return=0.01,
            annualized_return=0.02,
            sharpe=1.5,
            sortino=2.0,
            calmar=0.6,
            max_drawdown=-0.02,
            max_drawdown_duration_days=5,
            win_rate=0.5,
            avg_win=0.05,
            avg_loss=-0.03,
            avg_gross_exposure=0.5,
            turnover=1.5,
            total_fees=Decimal("0"),
        ),
        by_year={"2025": {"total_return": 0.01, "max_drawdown": -0.02, "sharpe": 1.5}},
    )


@pytest.mark.integration
async def test_save_writes_row(db_session: AsyncSession) -> None:
    result = _make_result()
    backtest_id = await save_backtest_result(session=db_session, result=result)
    await db_session.flush()

    row = (
        await db_session.execute(select(BacktestRun).where(BacktestRun.id == backtest_id))
    ).scalar_one()
    assert row.strategy_name == "test_strategy"
    assert row.start_date == date(2025, 1, 1)
    assert row.end_date == date(2025, 6, 30)
    assert row.initial_equity == Decimal("10000.0000")
    assert row.config_hash == "abc123"
    assert isinstance(row.equity_curve, dict)
    assert "points" in row.equity_curve
    assert len(row.equity_curve["points"]) == 2
    assert "summary" in row.summary
    assert "trades" in row.summary
    assert "by_year" in row.summary
    assert len(row.summary["trades"]) == 1


@pytest.mark.integration
async def test_save_supports_multiple_runs_same_strategy(db_session: AsyncSession) -> None:
    """Saving twice for the same strategy creates two rows (no upsert)."""
    await save_backtest_result(session=db_session, result=_make_result())
    await save_backtest_result(session=db_session, result=_make_result())
    rows = (
        (
            await db_session.execute(
                select(BacktestRun).where(BacktestRun.strategy_name == "test_strategy")
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 2
