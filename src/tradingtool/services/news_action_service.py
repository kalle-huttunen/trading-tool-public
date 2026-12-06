"""news_action_service — per-ticker quarantine policy (v2).

For each new NewsEvent row, find every (strategy, ticker) pair where the
event's tickers overlap the strategy's universe OR open positions. For
each pair, UPSERT a row into ticker_quarantines with
expires_at = received_at + 24h.

The strategy-level halt path is gone. Strategy halt still exists in
strategies_service but is no longer triggered here. Risk-driven halts
(operator, drawdown, drift, kill switch) own that path.

apply_actions returns one NewsActionResult per (event, action) tuple:
- One 'quarantine' result per matched (strategy, ticker).
- One 'skip_no_overlap' result per event with no matches.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import NewsEvent as NewsEventRow
from tradingtool.models import Position
from tradingtool.models import Strategy as StrategyRow
from tradingtool.schemas.news import NewsActionResult
from tradingtool.services.quarantine_service import quarantine_ticker
from tradingtool.strategies import resolve_strategy_class

logger = logging.getLogger(__name__)

_QUARANTINE_WINDOW = timedelta(hours=24)


async def apply_actions(
    session: AsyncSession,
    *,
    new_events: list[NewsEventRow],
) -> list[NewsActionResult]:
    """Evaluate *new_events* and apply the per-ticker quarantine policy.

    Mutates each NewsEventRow's audit fields:
      - action_taken='quarantine' on overlap (or 'skip_no_overlap' otherwise)
      - action_strategy / action_ticker stay null in the multi-pair case;
        the per-pair detail lives in ticker_quarantines.
      - actioned_at = now() when at least one pair was quarantined.
    """
    results: list[NewsActionResult] = []
    for row in new_events:
        per_event = await _evaluate_event(session, row=row)
        results.extend(per_event)
    await session.flush()
    return results


async def _evaluate_event(
    session: AsyncSession,
    *,
    row: NewsEventRow,
) -> list[NewsActionResult]:
    """Resolve one news event into 0+ NewsActionResult rows."""
    provider_eid = row.provider_event_id

    if not row.tickers:
        row.action_taken = "skip_no_overlap"
        return [
            NewsActionResult(
                provider_event_id=provider_eid,
                action="skip_no_overlap",
                reason="empty_tickers",
            )
        ]

    pairs = await _affected_pairs(session, row=row)
    if not pairs:
        row.action_taken = "skip_no_overlap"
        return [
            NewsActionResult(
                provider_event_id=provider_eid,
                action="skip_no_overlap",
            )
        ]

    expires_at = row.received_at + _QUARANTINE_WINDOW
    reason = f"news event {provider_eid}: {row.headline[:120]}"

    results: list[NewsActionResult] = []
    for strategy_name, ticker in pairs:
        await quarantine_ticker(
            session,
            strategy_name=strategy_name,
            ticker=ticker,
            expires_at=expires_at,
            source="news",
            reason=reason,
            news_event_id=row.id,
            started_at=row.received_at,
        )
        results.append(
            NewsActionResult(
                provider_event_id=provider_eid,
                action="quarantine",
                strategy_name=strategy_name,
                matched_ticker=ticker,
            )
        )
        logger.warning(
            "news_action quarantine event=%s strategy=%s ticker=%s expires=%s",
            provider_eid,
            strategy_name,
            ticker,
            expires_at.isoformat(),
        )

    row.action_taken = "quarantine"
    row.actioned_at = datetime.now(UTC)
    return results


async def _affected_pairs(
    session: AsyncSession,
    *,
    row: NewsEventRow,
) -> list[tuple[str, str]]:
    """Return (strategy_name, ticker) tuples for every overlap.

    Universe overlap is checked from the strategy CLASS (ClassVar
    `universe`). Position overlap walks the `positions` table for rows
    whose ticker is in the event's tickers list. Both contribute to the
    same set — `set(...)` dedups.
    """
    ticker_set = set(row.tickers)
    all_strategies = (
        (await session.execute(select(StrategyRow).order_by(StrategyRow.name))).scalars().all()
    )

    pairs: set[tuple[str, str]] = set()

    for strat in all_strategies:
        universe = _universe_for(strat.name)
        for ticker in row.tickers:
            if ticker in universe:
                pairs.add((strat.name, ticker))

    position_stmt = select(Position).where(Position.ticker.in_(ticker_set))
    open_positions = (await session.execute(position_stmt)).scalars().all()
    for pos in open_positions:
        pairs.add((pos.strategy_name, pos.ticker))

    return sorted(pairs)


def _universe_for(strategy_name: str) -> list[str]:
    """Return the universe list for *strategy_name* from the strategy class.

    Falls back to an empty list if the class can't be resolved (e.g., a
    synthetic test strategy name or a class that was de-registered).
    """
    try:
        cls = resolve_strategy_class(strategy_name)
        return list(cls.universe)
    except Exception:
        return []
