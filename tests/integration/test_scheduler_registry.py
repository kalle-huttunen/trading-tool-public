"""register_all_jobs — walks strategies + markets and adds APScheduler entries."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market
from tradingtool.services.scheduler.registry import register_all_jobs
from tradingtool.services.scheduler.runner import make_scheduler
from tradingtool.services.strategy_onboarding import ensure_strategy_rows
from tradingtool.settings import Settings


def _settings() -> Settings:
    return Settings(
        postgres_user="u",
        postgres_password="p",
        postgres_db="db",
    )


async def _seed_market(db_session: AsyncSession) -> None:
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
async def test_register_adds_tick_ingest_eod_and_poll(db_session: AsyncSession) -> None:
    await _seed_market(db_session)
    await ensure_strategy_rows(db_session)
    sched = make_scheduler(settings=_settings())
    await register_all_jobs(scheduler=sched, session=db_session, settings=_settings())
    job_ids = {job.id for job in sched.get_jobs()}
    assert "tick_dual_momentum_weekly" in job_ids
    assert "ingest_US" in job_ids
    assert "eod_US" in job_ids
    assert "poll_open_orders" in job_ids


@pytest.mark.integration
async def test_register_is_idempotent(db_session: AsyncSession) -> None:
    await _seed_market(db_session)
    await ensure_strategy_rows(db_session)
    sched = make_scheduler(settings=_settings())
    await register_all_jobs(scheduler=sched, session=db_session, settings=_settings())
    n_first = len(sched.get_jobs())
    await register_all_jobs(scheduler=sched, session=db_session, settings=_settings())
    n_second = len(sched.get_jobs())
    assert n_first == n_second


@pytest.mark.integration
async def test_register_skips_strategies_not_in_registry(db_session: AsyncSession) -> None:
    """A row in `strategies` whose name isn't in the in-memory registry is
    logged + skipped (operator removed the strategy file but the DB row remains)."""
    await _seed_market(db_session)
    await ensure_strategy_rows(db_session)
    from tradingtool.models import Strategy

    db_session.add(
        Strategy(
            name="phantom_strategy",
            markets=["US"],
            mode="paper",
            status="enabled",
            capital_allocated=Decimal("0"),
            capital_currency="EUR",
            config={},
            promotion_criteria={},
        )
    )
    await db_session.flush()
    sched = make_scheduler(settings=_settings())
    await register_all_jobs(scheduler=sched, session=db_session, settings=_settings())
    job_ids = {job.id for job in sched.get_jobs()}
    assert "tick_dual_momentum_weekly" in job_ids
    assert "tick_phantom_strategy" not in job_ids
