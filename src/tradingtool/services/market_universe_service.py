"""Per-market authoritative ticker list service.

Reads + writes for `market_universe`. Writes are transactional and
publish a `universe_changed` event via the realtime bus. The pre-trade
gate consults `is_subset` to enforce strategy.universe ⊆ market_universe.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from tradingtool.clients.brokers.base import BaseBroker

from tradingtool.models import (
    Market as _MarketRow,
)
from tradingtool.models import (
    MarketDataDaily as _BarRow,
)
from tradingtool.models import (
    MarketUniverse as _UniverseRow,
)
from tradingtool.models import (
    MarketUniverseHistory as _HistoryRow,
)

logger = logging.getLogger(__name__)

_TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")


@dataclass(frozen=True)
class UniverseTickerRow:
    """Rich row used by the API GET to populate /universe."""

    ticker: str
    bar_count: int
    last_ingest_at: date | None
    used_by: list[str]
    allow_remove: bool


@dataclass(frozen=True)
class UniverseChange:
    """Returned by add_ticker / remove_ticker / seed_from_strategies."""

    row: _UniverseRow | None
    history_entry: _HistoryRow


def _validate_ticker_format(ticker: str) -> None:
    """Tickers are 1-10 char uppercase A-Z (optional digits, dot, dash).

    Examples accepted: SPY, BRK.A, GOOGL, F.
    Examples rejected: lowercase, whitespace, special chars, > 10 chars.
    """
    if not _TICKER_RE.match(ticker):
        raise ValueError(f"ticker_invalid_format: {ticker!r}")


async def _market_exists(session: AsyncSession, market_code: str) -> bool:
    stmt = select(_MarketRow.code).where(_MarketRow.code == market_code)
    return (await session.execute(stmt)).scalar_one_or_none() is not None


async def get_universe(session: AsyncSession, market_code: str) -> list[str]:
    """Return the sorted ticker list for `market_code` (empty if not seeded)."""
    stmt = (
        select(_UniverseRow.ticker)
        .where(_UniverseRow.market_code == market_code)
        .order_by(_UniverseRow.ticker)
    )
    return list((await session.execute(stmt)).scalars().all())


async def is_subset(
    session: AsyncSession, market_code: str, tickers: Iterable[str]
) -> tuple[bool, list[str]]:
    """Return (ok, missing). `missing` lists tickers not in the market universe."""
    universe = set(await get_universe(session, market_code))
    requested = list(tickers)
    missing = [t for t in requested if t not in universe]
    return (len(missing) == 0, missing)


async def list_universe(session: AsyncSession, market_code: str) -> list[UniverseTickerRow]:
    """Join market_universe with bar aggregates and the in-process strategy
    registry to produce rich rows for the UI.

    `used_by` lists every strategy name (from `list_strategies()`) that
    declares the ticker for this market. `allow_remove` is the inverse
    of `used_by` being non-empty.
    """
    # Local import: avoid importing strategy modules at service-import time
    # (would force every strategy file to load on `python -c "import tradingtool"`).
    from tradingtool.strategies import list_strategies

    universe_stmt = (
        select(_UniverseRow.ticker)
        .where(_UniverseRow.market_code == market_code)
        .order_by(_UniverseRow.ticker)
    )
    tickers = list((await session.execute(universe_stmt)).scalars().all())

    bars_stmt = (
        select(
            _BarRow.ticker,
            func.max(_BarRow.asof).label("last_asof"),
            func.count().label("bars"),
        )
        .where(_BarRow.market_code == market_code)
        .group_by(_BarRow.ticker)
    )
    bars_by_ticker: dict[str, tuple[int, date | None]] = {
        row.ticker: (int(row.bars), row.last_asof)
        for row in (await session.execute(bars_stmt)).all()
    }

    used_by: dict[str, list[str]] = {t: [] for t in tickers}
    for cls in list_strategies():
        if market_code not in cls.markets:
            continue
        for ticker in cls.universe:
            if ticker in used_by:
                used_by[ticker].append(cls.name)

    out: list[UniverseTickerRow] = []
    for ticker in tickers:
        bar_count, last_asof = bars_by_ticker.get(ticker, (0, None))
        names = used_by[ticker]
        out.append(
            UniverseTickerRow(
                ticker=ticker,
                bar_count=bar_count,
                last_ingest_at=last_asof,
                used_by=names,
                allow_remove=len(names) == 0,
            )
        )
    return out


async def add_ticker(
    session: AsyncSession,
    *,
    market_code: str,
    ticker: str,
    changed_by: str,
    reason: str,
    broker: BaseBroker | None,
    skip_broker_probe: bool = False,
) -> UniverseChange:
    """Insert (market, ticker) after validating with the broker.

    Caller commits.

    Raises ValueError("market_unknown") if the market does not exist.
    Raises ValueError("ticker_invalid_format") on regex failure.
    Raises ValueError("ticker_not_found" | "ticker_inactive" | "ticker_not_tradable")
      based on broker probe result.
    Raises ValueError("ticker_already_in_universe") on duplicate.

    `skip_broker_probe=True` is the seam used by seed_from_strategies
    (Task 8) and operator-controlled scripts. Production user adds always
    probe the broker.
    """
    if not (1 <= len(changed_by) <= 128):
        raise ValueError("changed_by must be 1..128 chars")
    if not (1 <= len(reason) <= 1024):
        raise ValueError("reason must be 1..1024 chars")
    _validate_ticker_format(ticker)

    if not await _market_exists(session, market_code):
        raise ValueError("market_unknown")

    if not skip_broker_probe:
        if broker is None:
            raise ValueError("add_ticker requires a broker unless skip_broker_probe=True")
        asset = await broker.get_asset(ticker)
        if asset is None:
            raise ValueError("ticker_not_found")
        if asset.status != "active":
            raise ValueError("ticker_inactive")
        if not asset.tradable:
            raise ValueError("ticker_not_tradable")

    # Duplicate check before INSERT — gives a clean 409 instead of
    # a generic IntegrityError.
    existing_stmt = select(_UniverseRow.ticker).where(
        _UniverseRow.market_code == market_code,
        _UniverseRow.ticker == ticker,
    )
    if (await session.execute(existing_stmt)).scalar_one_or_none() is not None:
        raise ValueError("ticker_already_in_universe")

    now = datetime.now(UTC)
    row = _UniverseRow(
        market_code=market_code,
        ticker=ticker,
        created_at=now,
        created_by=changed_by,
    )
    session.add(row)
    history = _HistoryRow(
        market_code=market_code,
        ticker=ticker,
        action="add",
        changed_at=now,
        changed_by=changed_by,
        reason=reason,
    )
    session.add(history)
    await session.flush()

    from tradingtool.services import realtime_bus as _rb

    await _rb.publish(session, "universe_changed", key=market_code)

    logger.info(
        "market_universe_add market=%s ticker=%s changed_by=%s",
        market_code,
        ticker,
        changed_by,
    )
    return UniverseChange(row=row, history_entry=history)


async def seed_from_strategies(session: AsyncSession) -> list[UniverseChange]:
    """Insert any (market, ticker) declared by a registered strategy that
    isn't already in `market_universe`. Idempotent.

    Skips the broker probe because the strategy file already declares the
    ticker — we trust the strategy author. Skips with a logged warning if
    the declared market isn't in `markets` yet (defensive: lets onboarding
    run on a fresh DB before `scripts/seed_markets.py`).

    Caller commits.
    """
    from tradingtool.strategies import list_strategies

    changes: list[UniverseChange] = []
    for cls in list_strategies():
        for market_code in cls.markets:
            for ticker in cls.universe:
                try:
                    change = await add_ticker(
                        session,
                        market_code=market_code,
                        ticker=ticker,
                        changed_by="system:onboarding",
                        reason=f"seeded from strategy {cls.name}",
                        broker=None,
                        skip_broker_probe=True,
                    )
                except ValueError as exc:
                    msg = str(exc)
                    if "ticker_already_in_universe" in msg:
                        continue
                    if "market_unknown" in msg:
                        logger.warning(
                            "market_universe_seed_skip_market market=%s strategy=%s "
                            "(market row missing — run scripts/seed_markets.py first)",
                            market_code,
                            cls.name,
                        )
                        continue
                    raise
                logger.info(
                    "market_universe_seed market=%s ticker=%s from_strategy=%s",
                    market_code,
                    ticker,
                    cls.name,
                )
                changes.append(change)
    return changes


class UniverseRemoveConflictError(Exception):
    """Raised when a ticker is referenced by one or more registered strategies.

    The conflict set is the list of strategy names (from list_strategies())
    whose `markets` contains the market and whose `universe` contains the
    ticker. DB status (enabled/halted) is not consulted — the registry
    alone decides.
    """

    def __init__(self, strategies: list[str]) -> None:
        super().__init__(f"ticker_in_use: {strategies}")
        self.strategies = strategies


async def remove_ticker(
    session: AsyncSession,
    *,
    market_code: str,
    ticker: str,
    changed_by: str,
    reason: str,
) -> UniverseChange:
    """Delete (market, ticker). Caller commits.

    Raises ValueError("ticker_not_in_universe") if no row exists.
    Raises UniverseRemoveConflictError if any registered strategy declares it.
    """
    from tradingtool.strategies import list_strategies

    if not (1 <= len(changed_by) <= 128):
        raise ValueError("changed_by must be 1..128 chars")
    if not (1 <= len(reason) <= 1024):
        raise ValueError("reason must be 1..1024 chars")

    existing_stmt = select(_UniverseRow).where(
        _UniverseRow.market_code == market_code,
        _UniverseRow.ticker == ticker,
    )
    existing = (await session.execute(existing_stmt)).scalar_one_or_none()
    if existing is None:
        raise ValueError("ticker_not_in_universe")

    conflicts = sorted(
        cls.name
        for cls in list_strategies()
        if market_code in cls.markets and ticker in cls.universe
    )
    if conflicts:
        raise UniverseRemoveConflictError(strategies=conflicts)

    await session.execute(
        delete(_UniverseRow).where(
            _UniverseRow.market_code == market_code,
            _UniverseRow.ticker == ticker,
        )
    )

    now = datetime.now(UTC)
    history = _HistoryRow(
        market_code=market_code,
        ticker=ticker,
        action="remove",
        changed_at=now,
        changed_by=changed_by,
        reason=reason,
    )
    session.add(history)
    await session.flush()

    from tradingtool.services import realtime_bus as _rb

    await _rb.publish(session, "universe_changed", key=market_code)

    logger.info(
        "market_universe_remove market=%s ticker=%s changed_by=%s",
        market_code,
        ticker,
        changed_by,
    )
    return UniverseChange(row=None, history_entry=history)
