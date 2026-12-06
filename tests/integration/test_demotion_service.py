"""demote_strategy — operator-driven live → paper."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import (
    DailySnapshot,
    Market,
    Strategy,
    StrategyPromotionLog,
)
from tradingtool.services.promotion_service import (
    PromotionError,
    demote_strategy,
    promote_strategy,
)
from tradingtool.services.strategy_onboarding import ensure_strategy_rows


async def _seed_promoted(db_session: AsyncSession) -> None:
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
    await ensure_strategy_rows(db_session)
    start = date(2025, 1, 1)
    for i in range(100):
        db_session.add(
            DailySnapshot(
                strategy_name="dual_momentum_weekly",
                market_code="US",
                mode="paper",
                asof=start + timedelta(days=i),
                equity=Decimal("10000") + Decimal(i),
                cash=Decimal("0"),
                pnl_day=Decimal("1"),
                pnl_cumulative=Decimal(i),
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
    await db_session.flush()
    await promote_strategy(
        session=db_session,
        strategy_name="dual_momentum_weekly",
        capital_eur=Decimal("10000"),
        performed_by="test",
        force=True,
    )


@pytest.mark.integration
async def test_demote_flips_to_paper_and_writes_log(db_session: AsyncSession) -> None:
    await _seed_promoted(db_session)
    await demote_strategy(
        session=db_session,
        strategy_name="dual_momentum_weekly",
        performed_by="operator",
        reason="manual",
    )
    await db_session.flush()
    db_session.expire_all()
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert row.mode == "paper"

    log_rows = (
        (
            await db_session.execute(
                select(StrategyPromotionLog).where(
                    StrategyPromotionLog.strategy_name == "dual_momentum_weekly"
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(log_rows) == 2
    demotion = next(r for r in log_rows if r.to_mode == "paper")
    assert demotion.from_mode == "live"
    assert demotion.performed_by == "operator"


@pytest.mark.integration
async def test_demote_paper_strategy_raises(db_session: AsyncSession) -> None:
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
    await ensure_strategy_rows(db_session)
    with pytest.raises(PromotionError, match="not live"):
        await demote_strategy(
            session=db_session,
            strategy_name="dual_momentum_weekly",
            performed_by="operator",
            reason="test",
        )
