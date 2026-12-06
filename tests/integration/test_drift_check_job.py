"""drift_check_job — scheduled drift monitor + auto-halt on threshold breach."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import DailySnapshot, Market, Strategy
from tradingtool.models import Signal as SignalRow
from tradingtool.services.scheduler.jobs.drift import drift_check_job


async def _seed_pair_with_history(
    db_session: AsyncSession,
    *,
    twin_pnl_diff: Decimal = Decimal("0"),
    diverge_signals: bool = False,
) -> None:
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

    asof = date(2025, 7, 4)
    live_pnl = Decimal("100")
    twin_pnl = live_pnl + twin_pnl_diff

    for name, mode, pnl in [
        ("x", "live", live_pnl),
        ("x_paper_twin", "paper", twin_pnl),
    ]:
        for i in range(30):
            db_session.add(
                DailySnapshot(
                    strategy_name=name,
                    market_code="US",
                    mode=mode,
                    asof=asof - timedelta(days=29 - i),
                    equity=Decimal("10000") + pnl * Decimal(i) / Decimal(29),
                    cash=Decimal("0"),
                    pnl_day=Decimal("0"),
                    pnl_cumulative=pnl * Decimal(i) / Decimal(29),
                    drawdown=Decimal("0"),
                    positions_snapshot={},
                )
            )

    if diverge_signals:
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


@pytest.mark.integration
async def test_drift_check_no_breach_does_not_halt(db_session: AsyncSession) -> None:
    await _seed_pair_with_history(db_session)
    await drift_check_job(session=db_session, asof=date(2025, 7, 4))
    await db_session.flush()
    db_session.expire_all()
    row = (await db_session.execute(select(Strategy).where(Strategy.name == "x"))).scalar_one()
    assert row.status == "enabled"


@pytest.mark.integration
async def test_drift_check_pnl_gap_breach_halts(db_session: AsyncSession) -> None:
    await _seed_pair_with_history(db_session, twin_pnl_diff=Decimal("100"))
    await drift_check_job(session=db_session, asof=date(2025, 7, 4))
    await db_session.flush()
    db_session.expire_all()
    row = (await db_session.execute(select(Strategy).where(Strategy.name == "x"))).scalar_one()
    assert row.status == "halted"


@pytest.mark.integration
async def test_drift_check_signal_divergence_halts(db_session: AsyncSession) -> None:
    await _seed_pair_with_history(db_session, diverge_signals=True)
    await drift_check_job(session=db_session, asof=date(2025, 7, 4))
    await db_session.flush()
    db_session.expire_all()
    row = (await db_session.execute(select(Strategy).where(Strategy.name == "x"))).scalar_one()
    assert row.status == "halted"


@pytest.mark.integration
async def test_drift_check_skips_when_no_live_strategies(
    db_session: AsyncSession,
) -> None:
    db_session.add(
        Market(
            code="US",
            timezone="America/New_York",
            currency="USD",
            calendar="NYSE",
            broker_binding="alpaca",
        )
    )
    await db_session.flush()
    await drift_check_job(session=db_session, asof=date(2025, 7, 4))
