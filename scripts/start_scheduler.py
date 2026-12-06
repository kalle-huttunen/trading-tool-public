"""Start the scheduler as a long-running process.

Operator usage:
    docker compose exec app python scripts/start_scheduler.py

Runs forever until SIGINT/SIGTERM. Re-registers all jobs on each start
(idempotent — deterministic job IDs).
"""

from __future__ import annotations

import asyncio
import logging
import signal

from tradingtool.db import get_session
from tradingtool.services.scheduler import make_scheduler, register_all_jobs
from tradingtool.settings import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    settings = get_settings()
    scheduler = make_scheduler(settings=settings)
    async with get_session() as session:
        await register_all_jobs(scheduler=scheduler, session=session, settings=settings)
        await session.commit()
    scheduler.start()
    logger.info("scheduler_started jobs=%d", len(scheduler.get_jobs()))

    stop_event = asyncio.Event()

    def _shutdown(_signum: int) -> None:
        logger.info("scheduler_stopping signal=%d", _signum)
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _shutdown, sig)

    await stop_event.wait()
    scheduler.shutdown(wait=True)
    logger.info("scheduler_stopped")


if __name__ == "__main__":
    asyncio.run(main())
