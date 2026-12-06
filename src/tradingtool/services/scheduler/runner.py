"""APScheduler factory + lifecycle helpers.

Single FastAPI process hosts both the API and the scheduler. We use
AsyncIOScheduler so job functions can be `async def` and share the event
loop with the API.

MemoryJobStore is the v1 choice (see plan's Notes on design decisions).
Switching to PostgresJobStore later is a one-line change here; nothing
else in the codebase depends on the choice.
"""

from __future__ import annotations

import logging

from apscheduler.executors.asyncio import AsyncIOExecutor
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from tradingtool.settings import Settings

logger = logging.getLogger(__name__)


def make_scheduler(*, settings: Settings) -> AsyncIOScheduler:
    """Build a configured (not-yet-started) scheduler.

    Job defaults match spec sec 13's missed-tick policy:
      - misfire_grace_time=300 — a tick fires up to 5 minutes late, then drops
      - coalesce=True — multiple queued firings collapse to one
      - max_instances=1 — never overlap two ticks of the same job
    """
    del settings  # reserved for future per-env tuning
    scheduler: AsyncIOScheduler = AsyncIOScheduler(
        jobstores={"default": MemoryJobStore()},
        executors={"default": AsyncIOExecutor()},
        job_defaults={
            "misfire_grace_time": 300,
            "coalesce": True,
            "max_instances": 1,
        },
        timezone="UTC",
    )
    logger.info("scheduler_created executors=async_io jobstore=memory")
    return scheduler
