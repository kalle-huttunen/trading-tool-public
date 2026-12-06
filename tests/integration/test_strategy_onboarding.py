"""Round-trip integration test for ensure_strategy_rows.

Tests run with the production registry (which auto-loads
dual_momentum_weekly), but each test wraps in a transaction that rolls
back on teardown, so the DB stays clean across tests.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market, Strategy
from tradingtool.services.strategy_onboarding import ensure_strategy_rows


async def _seed_us_market(db_session: AsyncSession) -> None:
    """Onboarding now reads `markets.currency` to infer `capital_currency`,
    so the row must exist before strategies are inserted."""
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


@pytest.mark.integration
async def test_onboard_inserts_row_for_dual_momentum_weekly(db_session: AsyncSession) -> None:
    """First-time onboarding creates a row with paper-mode defaults."""
    await _seed_us_market(db_session)
    affected = await ensure_strategy_rows(db_session)
    assert affected >= 1  # at least dual_momentum_weekly

    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert row.mode == "paper"
    assert row.status == "enabled"
    assert row.markets == ["US"]
    assert row.capital_allocated == 0
    # capital_currency is inferred from the strategy's first market — dual_momentum_weekly
    # trades US (USD-denominated), so the row must come up in USD even if the operator
    # never touched it. Was historically a bare "EUR" default; that default leaked into
    # production rows that traded USD and broke cash math at the first fill.
    assert row.capital_currency == "USD"
    assert isinstance(row.promotion_criteria, dict)
    # Spec defaults — drift in PromotionCriteria default values would
    # flip this assertion.
    assert row.promotion_criteria["min_paper_days"] == 90
    assert row.promotion_criteria["min_sharpe"] == 1.0


@pytest.mark.integration
async def test_onboard_is_idempotent_on_replay(db_session: AsyncSession) -> None:
    """Re-running onboarding must not error and must not overwrite
    operator-controlled fields (mode, status, capital)."""
    await _seed_us_market(db_session)
    await ensure_strategy_rows(db_session)

    # Operator promotes the strategy to live and allocates capital.
    db_session.expire_all()
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    row.mode = "live"
    row.capital_allocated = 10_000  # type: ignore[assignment]
    await db_session.flush()

    # A subsequent re-onboarding (after a redeploy, say) must preserve those.
    await ensure_strategy_rows(db_session)
    db_session.expire_all()
    row_after = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert row_after.mode == "live", "onboarding must not reset mode"
    assert row_after.capital_allocated == 10_000, "onboarding must not reset capital"


@pytest.mark.integration
async def test_onboard_refreshes_class_metadata(db_session: AsyncSession) -> None:
    """If a strategy author tightens its promotion_criteria across a
    deploy, the new threshold must land in the DB on re-onboard."""
    await _seed_us_market(db_session)
    await ensure_strategy_rows(db_session)

    # Simulate stale stored criteria (an older deploy persisted these).
    db_session.expire_all()
    row = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    row.promotion_criteria = {"min_paper_days": 1, "min_sharpe": 0.1}  # type: ignore[assignment]
    await db_session.flush()

    # Re-onboard: criteria refresh from class defaults.
    await ensure_strategy_rows(db_session)
    db_session.expire_all()
    row_after = (
        await db_session.execute(select(Strategy).where(Strategy.name == "dual_momentum_weekly"))
    ).scalar_one()
    assert row_after.promotion_criteria["min_paper_days"] == 90
    assert row_after.promotion_criteria["min_sharpe"] == 1.0
