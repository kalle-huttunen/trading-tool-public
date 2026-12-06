"""Daily cash reconciliation: did the ledger get out of sync with fills?

If apply_fill_to_cash was ever bypassed (e.g., a manual INSERT INTO
fills for backfill, a bug in a new code path), the ledger drifts from
reality. This job rebuilds the expected balance from capital_allocated
+ Σ(fill cash effects since cash_anchor_at) and compares to
strategies.cash_balance. Drift > $0.01 raises ERROR + publishes a
cash_drift_detected SSE event.

Runs daily at 22:45 UTC (after drift_check at 22:15 and
refresh_promotion_status at 22:30).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session
from tradingtool.models import Fill, Order, Strategy
from tradingtool.services import realtime_bus
from tradingtool.services.cash_ledger_service import compute_fill_cash_delta

logger = logging.getLogger(__name__)

_TOLERANCE = Decimal("0.01")


@dataclass(frozen=True)
class CashDiscrepancy:
    strategy_name: str
    expected: Decimal
    actual: Decimal
    drift: Decimal  # actual - expected (signed)


@dataclass(frozen=True)
class ReconcileResult:
    discrepancies: list[CashDiscrepancy] = field(default_factory=list)


async def reconcile_cash(
    session: AsyncSession | None = None,
) -> ReconcileResult:
    """Recompute expected cash from fills and compare to the ledger.

    Returns a ReconcileResult listing every strategy whose ledger
    drifted beyond $0.01 from the expected value. Logs ERROR and
    publishes cash_drift_detected when discrepancies are found.

    Accepts an optional session for testing. When session is None,
    acquires its own session (scheduler path).
    """
    if session is not None:
        return await _run(session)
    async with get_session() as new_session:
        result = await _run(new_session)
        if result.discrepancies:
            await new_session.commit()
        return result


async def _run(session: AsyncSession) -> ReconcileResult:
    strategies = (await session.execute(select(Strategy))).scalars().all()

    discrepancies: list[CashDiscrepancy] = []
    for strategy in strategies:
        if strategy.cash_anchor_at is None:
            # Uninitialized strategy (never onboarded via the ledger).
            # The execution engine refuses to operate it, so nothing to
            # reconcile.
            continue

        fills_stmt = (
            select(Fill.qty, Fill.price, Fill.fee, Order.side)
            .join(Order, Fill.order_id == Order.id)
            .where(Order.strategy_name == strategy.name)
            .where(Fill.filled_at >= strategy.cash_anchor_at)
        )
        rows = (await session.execute(fills_stmt)).all()
        total_delta = sum(
            (
                compute_fill_cash_delta(
                    side=row.side,
                    qty=row.qty,
                    price=row.price,
                    fee=row.fee,
                )
                for row in rows
            ),
            Decimal("0"),
        )
        expected = strategy.capital_allocated + total_delta
        drift = strategy.cash_balance - expected
        if abs(drift) > _TOLERANCE:
            discrepancies.append(
                CashDiscrepancy(
                    strategy_name=strategy.name,
                    expected=expected,
                    actual=strategy.cash_balance,
                    drift=drift,
                )
            )

    if discrepancies:
        for d in discrepancies:
            logger.error(
                "cash_drift_detected strategy=%s expected=%s actual=%s drift=%s",
                d.strategy_name,
                d.expected,
                d.actual,
                d.drift,
            )
        await realtime_bus.publish(session, "cash_drift_detected")

    return ReconcileResult(discrepancies=discrepancies)
