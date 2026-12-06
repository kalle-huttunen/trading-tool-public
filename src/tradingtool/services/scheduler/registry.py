"""Register all scheduled jobs based on discovered strategies + markets.

Idempotent: deterministic job IDs let APScheduler's add_job(replace_existing=True)
overwrite previous registrations with the current state.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market
from tradingtool.services.scheduler.calendars import next_close_time
from tradingtool.services.scheduler.jobs.drift import drift_check_job
from tradingtool.services.scheduler.jobs.fx_ingest import fx_ingest_job
from tradingtool.services.scheduler.jobs.health import pre_open_health_check_job
from tradingtool.services.scheduler.jobs.ingest import ingest_market_data_job
from tradingtool.services.scheduler.jobs.news_ingest import news_ingest_job
from tradingtool.services.scheduler.jobs.poll import poll_open_orders_job
from tradingtool.services.scheduler.jobs.quarantine_sweep import (
    quarantine_sweep_job,
)
from tradingtool.services.scheduler.jobs.reconcile_cash import reconcile_cash
from tradingtool.services.scheduler.jobs.refresh_promotion import (
    refresh_promotion_status_job,
)
from tradingtool.services.scheduler.jobs.snapshot import eod_snapshot_job
from tradingtool.services.scheduler.jobs.tick import tick_strategy_job
from tradingtool.settings import Settings
from tradingtool.strategies import resolve_strategy_class
from tradingtool.strategies.base import Cadence

logger = logging.getLogger(__name__)


async def register_all_jobs(
    *,
    scheduler: AsyncIOScheduler,
    session: AsyncSession,
    settings: Settings,
) -> None:
    """Walk strategies + markets and register every job. Idempotent.

    Strategy for idempotency: remove all pending jobs first, then re-add
    fresh. APScheduler's `add_job(replace_existing=True)` doesn't behave
    correctly while the scheduler is unstarted (pending-jobs list doesn't
    dedup by id). Clearing first and re-adding is reliable in both
    started and unstarted modes.
    """
    del settings  # reserved for future use
    scheduler.remove_all_jobs()
    markets = list((await session.execute(select(Market))).scalars().all())
    for market in markets:
        _register_ingest_job(scheduler, market)
        _register_eod_job(scheduler, market)

    scheduler.add_job(
        poll_open_orders_job,
        trigger=IntervalTrigger(seconds=30),
        id="poll_open_orders",
        replace_existing=True,
    )

    # news_ingest every 60s (defensive layer — halt-on-news tripwire).
    scheduler.add_job(
        news_ingest_job,
        trigger=IntervalTrigger(seconds=60),
        id="news_ingest",
        replace_existing=True,
    )

    # drift_check daily at 22:15 UTC (spec sec 13).
    scheduler.add_job(
        drift_check_job,
        trigger=CronTrigger(hour=22, minute=15),
        id="drift_check",
        replace_existing=True,
    )

    # refresh_promotion_status daily at 22:30 UTC (right after drift_check).
    scheduler.add_job(
        refresh_promotion_status_job,
        trigger=CronTrigger(hour=22, minute=30),
        id="refresh_promotion_status",
        replace_existing=True,
    )

    # reconcile_cash daily at 22:45 UTC (after refresh_promotion_status).
    scheduler.add_job(
        reconcile_cash,
        trigger=CronTrigger(hour=22, minute=45),
        id="reconcile_cash",
        replace_existing=True,
    )

    # pre_open_health_check Mon-Fri at 13:00 UTC (~30 min before NYSE open).
    scheduler.add_job(
        pre_open_health_check_job,
        trigger=CronTrigger(day_of_week="mon-fri", hour=13, minute=0),
        id="pre_open_health_check",
        replace_existing=True,
    )

    # fx_ingest daily at 17:00 UTC (after ECB publishes ~16:00 UTC).
    scheduler.add_job(
        fx_ingest_job,
        trigger=CronTrigger(hour=17, minute=0),
        id="fx_ingest",
        replace_existing=True,
    )

    # quarantine_sweep daily at 00:10 UTC (retention maintenance: delete rows > 30d).
    scheduler.add_job(
        quarantine_sweep_job,
        trigger=CronTrigger(hour=0, minute=10),
        id="quarantine_sweep",
        replace_existing=True,
    )

    from tradingtool.models import Strategy as _StrategyRow

    strategy_rows = (await session.execute(select(_StrategyRow))).scalars().all()
    for row in strategy_rows:
        try:
            cls = resolve_strategy_class(row.name)
        except KeyError:
            logger.warning(
                "register_skip_unregistered_strategy name=%s "
                "(DB row present but class missing from code)",
                row.name,
            )
            continue
        _register_tick_job(scheduler, row.name, cls.cadence, row.markets[0], markets)

    job_ids = sorted(j.id for j in scheduler.get_jobs())
    logger.info("register_all_jobs_ok jobs=%d ids=%s", len(job_ids), job_ids)


def _register_ingest_job(scheduler: AsyncIOScheduler, market: Market) -> None:
    close_h, close_m = _market_close_hour_minute_utc(market.calendar, offset_minutes=30)
    scheduler.add_job(
        ingest_market_data_job,
        trigger=CronTrigger(day_of_week="mon-fri", hour=close_h, minute=close_m),
        id=f"ingest_{market.code}",
        kwargs={"market_code": market.code},
        replace_existing=True,
    )


def _register_eod_job(scheduler: AsyncIOScheduler, market: Market) -> None:
    close_h, close_m = _market_close_hour_minute_utc(market.calendar, offset_minutes=60)
    scheduler.add_job(
        eod_snapshot_job,
        trigger=CronTrigger(day_of_week="mon-fri", hour=close_h, minute=close_m),
        id=f"eod_{market.code}",
        kwargs={"market_code": market.code},
        replace_existing=True,
    )


def _register_tick_job(
    scheduler: AsyncIOScheduler,
    strategy_name: str,
    cadence: Cadence,
    market_code: str,
    markets: list[Market],
) -> None:
    market = next(m for m in markets if m.code == market_code)
    close_h, close_m = _market_close_hour_minute_utc(market.calendar, offset_minutes=1)
    trigger: CronTrigger
    if cadence == Cadence.DAILY_AFTER_CLOSE:
        trigger = CronTrigger(day_of_week="mon-fri", hour=close_h, minute=close_m)
    elif cadence == Cadence.WEEKLY_FRIDAY_CLOSE:
        trigger = CronTrigger(day_of_week="fri", hour=close_h, minute=close_m)
    elif cadence == Cadence.MONTHLY_FIRST_BDAY:
        trigger = CronTrigger(day="1-7", day_of_week="mon", hour=close_h, minute=close_m)
    elif cadence == Cadence.INTRADAY_15MIN:
        raise NotImplementedError("intraday cadence not in v1 scheduler scope")
    else:
        raise ValueError(f"unknown cadence: {cadence}")

    scheduler.add_job(
        tick_strategy_job,
        trigger=trigger,
        id=f"tick_{strategy_name}",
        kwargs={"strategy_name": strategy_name},
        replace_existing=True,
    )


def _market_close_hour_minute_utc(calendar_name: str, *, offset_minutes: int) -> tuple[int, int]:
    """Get the cron-ready (hour, minute) in UTC for market_close + offset."""
    from datetime import UTC

    close = next_close_time(calendar_name, date.today())
    target = close + timedelta(minutes=offset_minutes)
    target_utc = target.astimezone(UTC)
    return target_utc.hour, target_utc.minute
