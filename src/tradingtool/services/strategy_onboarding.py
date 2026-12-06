"""Strategy onboarding — bridge in-memory registry to the `strategies` table.

Auto-discovery (strategies/__init__.py) populates the in-memory registry
on every process start. Onboarding turns that registry into one row per
strategy in the `strategies` table, so paper/live mode + capital allocation
persist across restarts.

INSERT vs UPDATE policy:
  - First time a strategy is seen → INSERT with paper-mode defaults
    (mode='paper', status='enabled', capital_allocated=0, currency='EUR').
  - Subsequent runs → UPDATE only the class-level metadata that may have
    drifted across a deploy: `markets` and `promotion_criteria`. NEVER
    overwrite `mode`, `status`, `capital_allocated`, `capital_currency`,
    or `config` — those are operator-controlled and must survive
    redeploys.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import Market, Strategy
from tradingtool.strategies import list_strategies

logger = logging.getLogger(__name__)

# Fallback when a strategy declares a market that hasn't been seeded yet.
# Operators can still override the value after first insert.
_DEFAULT_CURRENCY = "EUR"


async def ensure_strategy_rows(session: AsyncSession) -> int:
    """Upsert one row per discovered strategy. Returns rows affected.

    Idempotent: re-run after every deploy. Preserves operator-controlled
    fields (mode, status, capital) on subsequent runs.

    `capital_currency` for newly inserted rows is inferred from the
    strategy's first market (via `markets.currency`). On UPDATE conflicts
    the existing operator-controlled currency is preserved.
    """
    classes = list_strategies()
    if not classes:
        logger.info("ensure_strategy_rows_empty: no strategies discovered")
        return 0

    referenced_codes = {code for cls in classes for code in cls.markets}
    market_currency: dict[str, str] = {}
    if referenced_codes:
        result = await session.execute(
            select(Market.code, Market.currency).where(Market.code.in_(referenced_codes))
        )
        market_currency = {row.code: row.currency for row in result}

    rows: list[dict[str, Any]] = [
        {
            "name": cls.name,
            "markets": cls.markets,
            "mode": "paper",
            "status": "enabled",
            "capital_allocated": 0,
            "capital_currency": (
                market_currency.get(cls.markets[0], _DEFAULT_CURRENCY)
                if cls.markets
                else _DEFAULT_CURRENCY
            ),
            "config": {},
            "promotion_criteria": cls.promotion_criteria.model_dump(),
        }
        for cls in classes
    ]

    stmt = pg_insert(Strategy).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["name"],
        set_={
            # Class-level metadata that may legitimately change across deploys.
            "markets": stmt.excluded.markets,
            "promotion_criteria": stmt.excluded.promotion_criteria,
            "updated_at": func.now(),
            # Intentionally NOT updated on conflict:
            #   mode, status, capital_allocated, capital_currency, config
            # Those are operator-controlled; an automated onboarding run
            # must not stomp on them.
        },
    )
    result = await session.execute(stmt)
    await session.flush()
    rowcount: int = getattr(result, "rowcount", 0) or 0
    logger.info(
        "ensure_strategy_rows_ok strategies=%d rows_affected=%d",
        len(classes),
        rowcount,
    )
    return rowcount
