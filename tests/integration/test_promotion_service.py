"""promote_strategy — atomic transaction, paper-twin auto-spawn, criteria gate."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import (
    DailySnapshot,
    Market,
    Strategy,
    StrategyPromotionLog,
)
from tradingtool.services.promotion_service import (
    PromotionCriteriaNotMet,
    PromotionError,
    promote_strategy,
)
from tradingtool.services.strategy_onboarding import ensure_strategy_rows


async def _seed_market_and_strategy(db_session: AsyncSession) -> None:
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


async def _seed_passing_paper_history(db_session: AsyncSession, *, days: int = 100) -> None:
    """Seed daily snapshots — sufficient days but Sharpe + other criteria may not pass."""
    start = date(2025, 1, 1)
    base = Decimal("10000")
    for i in range(days):
        equity = base + Decimal(i)
        prev = base + Decimal(i - 1) if i > 0 else base
        db_session.add(
            DailySnapshot(
                strategy_name="dual_momentum_weekly",
                market_code="US",
                mode="paper",
                asof=start + timedelta(days=i),
                equity=equity,
                cash=Decimal("0"),
                pnl_day=equity - prev,
                pnl_cumulative=equity - base,
                drawdown=Decimal("0"),
                positions_snapshot={},
            )
        )
    await db_session.flush()


@pytest.mark.integration
async def test_promote_fails_when_criteria_not_met(db_session: AsyncSession) -> None:
    """Brand-new strategy (no paper history) → fails min_paper_days etc."""
    await _seed_market_and_strategy(db_session)
    with pytest.raises(PromotionCriteriaNotMet) as exc:
        await promote_strategy(
            session=db_session,
            strategy_name="dual_momentum_weekly",
            capital_eur=Decimal("10000"),
            performed_by="test",
        )
    assert "min_paper_days" in str(exc.value)


@pytest.mark.integration
async def test_promote_flips_mode_and_writes_log(db_session: AsyncSession) -> None:
    """Happy path with force=True: criteria-not-met override → mode=live + log row + twin."""
    await _seed_market_and_strategy(db_session)
    await _seed_passing_paper_history(db_session, days=100)
    await promote_strategy(
        session=db_session,
        strategy_name="dual_momentum_weekly",
        capital_eur=Decimal("25000"),
        performed_by="test",
        force=True,
    )
    await db_session.flush()

    db_session.expire_all()
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert row.mode == "live"
    assert row.capital_allocated == Decimal("25000.0000")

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
    assert len(log_rows) == 1
    assert log_rows[0].from_mode == "paper"
    assert log_rows[0].to_mode == "live"
    assert log_rows[0].capital == Decimal("25000.0000")
    assert log_rows[0].performed_by == "test"

    twin = (
        await db_session.execute(
            select(Strategy).where(Strategy.name == "dual_momentum_weekly_paper_twin")
        )
    ).scalar_one()
    assert twin.mode == "paper"
    assert twin.status == "enabled"
    assert twin.markets == ["US"]


@pytest.mark.integration
async def test_promote_idempotency_re_promote_already_live_fails(
    db_session: AsyncSession,
) -> None:
    await _seed_market_and_strategy(db_session)
    await _seed_passing_paper_history(db_session, days=100)
    await promote_strategy(
        session=db_session,
        strategy_name="dual_momentum_weekly",
        capital_eur=Decimal("10000"),
        performed_by="test",
        force=True,
    )
    with pytest.raises(PromotionError, match="already live"):
        await promote_strategy(
            session=db_session,
            strategy_name="dual_momentum_weekly",
            capital_eur=Decimal("20000"),
            performed_by="test",
            force=True,
        )


@pytest.mark.integration
async def test_promote_unknown_strategy_raises(db_session: AsyncSession) -> None:
    await _seed_market_and_strategy(db_session)
    with pytest.raises(PromotionError, match="not found"):
        await promote_strategy(
            session=db_session,
            strategy_name="nonexistent",
            capital_eur=Decimal("10000"),
            performed_by="test",
            force=True,
        )


@pytest.mark.integration
async def test_promote_resets_cash_on_live_strategy_with_prior_paper_history(
    db_session: AsyncSession,
) -> None:
    """A paper strategy with prior trading (cash != capital) gets its cash
    hard-reset on promote to match the new live capital."""
    await _seed_market_and_strategy(db_session)
    # Simulate prior trading: cash drifted from the original 10k to 8500
    await db_session.execute(
        update(Strategy)
        .where(Strategy.name == "dual_momentum_weekly")
        .values(cash_balance=Decimal("8500"))
    )
    await db_session.flush()

    await promote_strategy(
        session=db_session,
        strategy_name="dual_momentum_weekly",
        capital_eur=Decimal("5000"),
        performed_by="ops_smoke",
        force=True,
    )
    await db_session.flush()

    db_session.expire_all()
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert row.mode == "live"
    assert row.capital_allocated == Decimal("5000")
    assert row.cash_balance == Decimal("5000"), (
        "live cash must equal the NEW live capital, not the leftover paper cash"
    )
    assert row.cash_anchor_at is not None
    # Anchor must be recent (within the last minute)
    assert (datetime.now(UTC) - row.cash_anchor_at).total_seconds() < 60


@pytest.mark.integration
async def test_promote_initializes_cash_on_paper_twin(
    db_session: AsyncSession,
) -> None:
    """The auto-spawned paper twin's cash_balance also equals capital_allocated."""
    await _seed_market_and_strategy(db_session)

    await promote_strategy(
        session=db_session,
        strategy_name="dual_momentum_weekly",
        capital_eur=Decimal("5000"),
        performed_by="ops_smoke",
        force=True,
    )
    await db_session.flush()

    db_session.expire_all()
    twin = (
        await db_session.execute(
            select(Strategy).where(Strategy.name == "dual_momentum_weekly_paper_twin")
        )
    ).scalar_one()
    assert twin.mode == "paper"
    assert twin.capital_allocated == Decimal("5000")
    assert twin.cash_balance == Decimal("5000")
    assert twin.cash_anchor_at is not None, "twin must have an anchor for reconciliation"
