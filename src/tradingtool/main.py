"""FastAPI application entrypoint.

Run with: uvicorn tradingtool.main:app --host 0.0.0.0 --port 8000

Lifespan: when `ENABLE_SCHEDULER_LIFESPAN=true`, the APScheduler scheduler
is constructed + jobs registered + started during app startup, and stopped
cleanly during shutdown. The default is OFF so tests + dev API runs don't
implicitly start cron jobs; the `make scheduler-start` workflow remains
the canonical operator path.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from tradingtool.api.backtests import router as backtests_router
from tradingtool.api.dashboard import router as dashboard_router
from tradingtool.api.events import router as events_router
from tradingtool.api.health import router as health_router
from tradingtool.api.promotion import router as promotion_router
from tradingtool.api.strategies import router as strategies_router
from tradingtool.api.system import router as system_router
from tradingtool.db import get_session
from tradingtool.settings import get_settings

# Honor LOG_LEVEL on the tradingtool + apscheduler loggers so scheduler
# boot, job firing, and service-layer events surface in `docker compose
# logs app`. Without this, INFO-level emits from `logger.info(...)` are
# dropped (Python's default root level is WARNING). Uvicorn's own loggers
# stay independent — this only attaches handlers to our namespaces.
_LOG_LEVEL = get_settings().log_level.upper()
_LOG_HANDLER = logging.StreamHandler()
_LOG_HANDLER.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
for _name in ("tradingtool", "apscheduler"):
    _l = logging.getLogger(_name)
    if not any(isinstance(h, logging.StreamHandler) for h in _l.handlers):
        _l.addHandler(_LOG_HANDLER)
    _l.setLevel(_LOG_LEVEL)
    _l.propagate = False

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    scheduler = None
    if settings.enable_scheduler_lifespan:
        from tradingtool.services import make_scheduler, register_all_jobs

        scheduler = make_scheduler(settings=settings)
        async with get_session() as session:
            await register_all_jobs(scheduler=scheduler, session=session, settings=settings)
        scheduler.start()
        app.state.scheduler = scheduler
        logger.info("lifespan_scheduler_started")
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
            logger.info("lifespan_scheduler_stopped")


app = FastAPI(
    title="Trading Tool",
    version="0.0.1",
    description="Personal-grade systematic trading platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(dashboard_router)
app.include_router(strategies_router)
app.include_router(promotion_router)
app.include_router(backtests_router)
app.include_router(system_router)
app.include_router(events_router)
