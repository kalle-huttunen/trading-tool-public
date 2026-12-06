"""Operator CLI for fx_ingest_job.

Usage:
    docker compose exec app python scripts/ingest_fx_rates.py
"""

from __future__ import annotations

import asyncio

from tradingtool.services.scheduler.jobs.fx_ingest import fx_ingest_job


async def main() -> None:
    n = await fx_ingest_job()
    print(f"fx_ingest_ok rows={n}")


if __name__ == "__main__":
    asyncio.run(main())
