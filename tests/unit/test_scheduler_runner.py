"""Scheduler runner — factory + lifecycle."""

from apscheduler.executors.asyncio import AsyncIOExecutor
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from tradingtool.services.scheduler.runner import make_scheduler
from tradingtool.settings import Settings


def _settings() -> Settings:
    return Settings(
        postgres_user="u",
        postgres_password="p",
        postgres_db="db",
    )


def test_make_scheduler_returns_async_io_scheduler() -> None:
    sched = make_scheduler(settings=_settings())
    assert isinstance(sched, AsyncIOScheduler)
    assert not sched.running


def test_scheduler_uses_async_io_executor() -> None:
    sched = make_scheduler(settings=_settings())
    assert isinstance(sched._executors["default"], AsyncIOExecutor)


def test_scheduler_uses_memory_job_store() -> None:
    sched = make_scheduler(settings=_settings())
    assert isinstance(sched._jobstores["default"], MemoryJobStore)


def test_scheduler_misfire_policy_documents_skip_not_retry() -> None:
    """The job_defaults bundle is what enforces spec sec 13's missed-tick
    policy: misfire_grace_time bounds late firing; coalesce collapses
    queued duplicates."""
    sched = make_scheduler(settings=_settings())
    defaults = sched._job_defaults
    assert defaults["misfire_grace_time"] == 300
    assert defaults["coalesce"] is True
    assert defaults["max_instances"] == 1
