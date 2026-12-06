"""Seed reference market rows.

v1 seeds only the US market. EU markets are added in plans 2+ when their
broker integrations land.

Run inside the app container:
    docker compose exec app python scripts/seed_markets.py
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session
from tradingtool.models import Market

V1_MARKETS = [
    {
        "code": "US",
        "timezone": "America/New_York",
        "currency": "USD",
        "calendar": "NYSE",
        "broker_binding": "alpaca",
    },
]


async def seed_markets(session: AsyncSession) -> None:
    """Idempotent: skip rows whose `code` already exists."""
    result = await session.execute(select(Market.code))
    existing = {row[0] for row in result.all()}
    for row in V1_MARKETS:
        if row["code"] in existing:
            continue
        session.add(Market(**row))
    await session.flush()


async def main() -> None:
    async with get_session() as session:
        await seed_markets(session)
        await session.commit()
    print(f"Seeded {len(V1_MARKETS)} market(s).")


if __name__ == "__main__":
    asyncio.run(main())
