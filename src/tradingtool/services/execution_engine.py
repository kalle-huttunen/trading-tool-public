"""Execution engine.

Translates strategy intent (Signal list) into orders, applies risk caps
and pre-trade checks, submits to the broker, and persists the result.

Two layers:

  1. signals_to_orders(...) — pure function shared by backtest and live.
     Takes Signal list + current state + sizing prices + risk config;
     returns list[Order] (some accepted, some rejected with reason).
  2. submit_orders(...) — async path that runs pre-trade checks and
     calls broker.submit_order() for each accepted order, with retries.

execute_strategy_tick(...) — orchestrator the scheduler invokes.

This file grows across Plan 5; tasks 1-7 add layers in order.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class RejectionReason(StrEnum):
    """Why an order didn't make it to the broker.

    Distinguishable kinds so alerts can branch on cause:
      - RISK_*  : per-strategy / system risk caps tripped
      - GATE_*  : operator-controlled gates (halt, kill switch)
        GATE_UNIVERSE_NOT_SUBSET: strategy declares a ticker missing from
          market_universe; halt before the broker round-trip
      - PRE_*   : transient pre-trade-check failures (market closed)
    """

    RISK_POSITION_CAP = "risk_position_cap"
    RISK_GROSS_EXPOSURE_CAP = "risk_gross_exposure_cap"
    RISK_CASH_INSUFFICIENT = "risk_cash_insufficient"
    GATE_STRATEGY_HALTED = "gate_strategy_halted"
    GATE_LIVE_TRADING_DISABLED = "gate_live_trading_disabled"
    GATE_SYSTEM_LIVE_STRATEGY_LIMIT = "gate_system_live_strategy_limit"
    GATE_SYSTEM_LIVE_KILL = "gate_system_live_kill"
    GATE_UNIVERSE_NOT_SUBSET = "gate_universe_not_subset"
    PRE_MARKET_CLOSED = "pre_market_closed"
    PRE_BROKER_UNREACHABLE = "pre_broker_unreachable"


class ProposedOrder(BaseModel):
    """An order shape that may or may not survive risk caps.

    Output of the signal-diff math; input to apply_risk_caps. After risk
    caps run, an unrejected ProposedOrder becomes an `Order` with
    status='submitting'; a rejected one becomes status='rejected'.
    """

    model_config = ConfigDict(frozen=True)

    ticker: str
    side: Literal["buy", "sell"]
    qty: Decimal  # always positive
    order_type: Literal["market", "limit"] = "market"
    limit_price: Decimal | None = None


# ============================================================================
# signals_to_orders — pure function (Task 3)
# ============================================================================
import logging  # noqa: E402
from collections.abc import Sequence  # noqa: E402

from tradingtool.schemas import (  # noqa: E402
    Exit,
    Order,
    Signal,
    TargetShares,
    TargetWeight,
)
from tradingtool.strategies.base import RiskConfig  # noqa: E402

logger = logging.getLogger(__name__)


def signals_to_orders(
    *,
    signals: Sequence[Signal],
    current_positions: dict[str, Decimal],
    equity: Decimal,
    cash: Decimal,
    sizing_prices: dict[str, Decimal],
    risk_config: RiskConfig,
    strategy_name: str,
    market_code: str,
    mode: Literal["paper", "live"],
    quarantined_tickers: set[str],
) -> list[Order]:
    """Translate strategy intent into concrete Order objects.

    Pipeline:
      1. Reduce signals to per-ticker targets (last write wins).
      2. Compute delta vs current position.
      3. Build ProposedOrder list (skip zero-deltas).
      4. Drop buy orders whose ticker is in quarantined_tickers.
      5. Apply risk caps (risk_service.apply_risk_caps).
      6. Materialize Order objects (status='submitting' or 'rejected').

    `cash` is the real ledger balance fetched before this call — it is
    passed directly to apply_risk_caps for the cash-sufficiency check.

    `quarantined_tickers` is a set of tickers that may not be bought this
    tick (e.g. quarantined due to a news event). Sells/exits pass through
    unconditionally — the gate never blocks risk-reducing orders.

    Used by both the backtest engine (sizing_prices = next-day open) and
    the live execution path (sizing_prices = last close).
    """
    targets = _signals_to_target_qtys(
        signals=signals,
        equity=equity,
        sizing_prices=sizing_prices,
    )
    proposed = _targets_to_proposed_orders(targets=targets, current_positions=current_positions)

    if quarantined_tickers:
        filtered: list[ProposedOrder] = []
        for p in proposed:
            if p.side == "buy" and p.ticker in quarantined_tickers:
                logger.info(
                    "exec_drop_quarantined strategy=%s ticker=%s side=%s qty=%s",
                    strategy_name,
                    p.ticker,
                    p.side,
                    p.qty,
                )
                continue
            filtered.append(p)
        proposed = filtered

    from tradingtool.services.risk_service import apply_risk_caps

    risk_results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions=current_positions,
        equity=equity,
        cash=cash,
        sizing_prices=sizing_prices,
        risk_config=risk_config,
    )

    orders: list[Order] = []
    for result in risk_results:
        if result.accepted:
            status = "submitting"
            reason = None
        else:
            status = "rejected"
            reason = result.rejection.value if result.rejection else None
            logger.info(
                "order_rejected strategy=%s ticker=%s side=%s qty=%s reason=%s",
                strategy_name,
                result.proposed.ticker,
                result.proposed.side,
                result.proposed.qty,
                reason,
            )
        orders.append(
            Order(
                strategy_name=strategy_name,
                market_code=market_code,
                mode=mode,
                ticker=result.proposed.ticker,
                side=result.proposed.side,
                qty=result.proposed.qty,
                order_type=result.proposed.order_type,
                limit_price=result.proposed.limit_price,
                status=status,
                rejection_reason=reason,
            )
        )
    return orders


def _signals_to_target_qtys(
    *,
    signals: Sequence[Signal],
    equity: Decimal,
    sizing_prices: dict[str, Decimal],
) -> dict[str, Decimal]:
    """Reduce signals into a per-ticker target quantity dict.

    Last write wins on duplicate tickers. Tickers whose sizing price is
    missing are dropped (with a log line) — the engine can't size them.
    """
    from decimal import ROUND_DOWN

    targets: dict[str, Decimal] = {}
    for sig in signals:
        if isinstance(sig, TargetWeight):
            if sig.ticker not in sizing_prices:
                logger.warning("signals_to_orders_skip_no_price ticker=%s", sig.ticker)
                continue
            target_value = equity * Decimal(str(sig.weight))
            target_shares = (target_value / sizing_prices[sig.ticker]).to_integral_value(
                rounding=ROUND_DOWN
            )
            targets[sig.ticker] = target_shares
        elif isinstance(sig, TargetShares):
            targets[sig.ticker] = Decimal(sig.qty)
        elif isinstance(sig, Exit):
            targets[sig.ticker] = Decimal(0)
    return targets


def _targets_to_proposed_orders(
    *,
    targets: dict[str, Decimal],
    current_positions: dict[str, Decimal],
) -> list[ProposedOrder]:
    """Translate per-ticker targets into ProposedOrder deltas.

    Zero deltas are filtered. Tickers held but not in targets are NOT
    auto-exited (matches the backtest engine's pre-Plan-5 behavior).
    """
    proposed: list[ProposedOrder] = []
    for ticker, target_qty in targets.items():
        current_qty = current_positions.get(ticker, Decimal("0"))
        delta = target_qty - current_qty
        if delta == 0:
            continue
        if delta > 0:
            proposed.append(ProposedOrder(ticker=ticker, side="buy", qty=delta))
        else:
            proposed.append(ProposedOrder(ticker=ticker, side="sell", qty=-delta))
    return proposed


# ============================================================================
# Pre-trade checks (Task 4)
# ============================================================================
from tradingtool.clients.brokers.base import BaseBroker  # noqa: E402
from tradingtool.settings import Settings  # noqa: E402


class PreTradeContext(BaseModel):
    """Inputs the pre-trade gate needs that aren't on the broker itself."""

    model_config = ConfigDict(frozen=True)

    strategy_name: str
    strategy_mode: Literal["paper", "live"]
    strategy_status: Literal["enabled", "halted"]
    live_strategy_count: int  # number of strategies with mode='live' system-wide


async def check_pre_trade(
    *,
    ctx: PreTradeContext,
    broker: BaseBroker,
    settings: Settings,
    session: AsyncSession | None = None,
) -> RejectionReason | None:
    """Run pre-trade gates. Returns the first failure, or None if all pass.

    `session` is optional for backwards compatibility with unit tests; when
    provided AND mode='live', consults system_settings.live_kill_engaged.
    """
    # 1. Strategy halt (operator-set, mode-independent).
    if ctx.strategy_status == "halted":
        return RejectionReason.GATE_STRATEGY_HALTED

    # 2. Live-mode gates. Reads route through runtime_settings_service when a
    # session is available, so UI toggles take effect on the next pre-trade
    # check without a restart. Falls back to the cached Settings object only
    # when no session is provided (legacy unit-test callers).
    if ctx.strategy_mode == "live":
        if session is not None:
            from tradingtool.services import runtime_settings_service as _rss
            from tradingtool.services.system_kill_switch import is_live_kill_engaged

            live_enabled = await _rss.get_live_trading_enabled(session)
            max_live = await _rss.get_max_live_strategies(session)
            if not live_enabled:
                return RejectionReason.GATE_LIVE_TRADING_DISABLED
            if ctx.live_strategy_count > max_live:
                return RejectionReason.GATE_SYSTEM_LIVE_STRATEGY_LIMIT
            if await is_live_kill_engaged(session=session):
                return RejectionReason.GATE_SYSTEM_LIVE_KILL
        else:
            if not settings.live_trading_enabled:
                return RejectionReason.GATE_LIVE_TRADING_DISABLED
            if ctx.live_strategy_count > settings.system_max_live_strategies:
                return RejectionReason.GATE_SYSTEM_LIVE_STRATEGY_LIMIT

    # 3. Universe subset (DB lookup — must come before the broker round-trip).
    # Strategies declare their universe in code; this gate enforces that the
    # operator-owned market_universe is a superset. Unit-test callers pass
    # session=None and skip this gate (no DB to consult).
    if session is not None:
        import logging as _logging

        from tradingtool.services import market_universe_service as _muvs

        try:
            from tradingtool.strategies import get_strategy

            cls = get_strategy(ctx.strategy_name)
        except KeyError:
            _logging.getLogger(__name__).warning(
                "pre_trade_subset_check_skip_unknown_strategy strategy=%s",
                ctx.strategy_name,
            )
        else:
            for market_code in cls.markets:
                ok, missing = await _muvs.is_subset(
                    session=session,
                    market_code=market_code,
                    tickers=cls.universe,
                )
                if not ok:
                    _logging.getLogger(__name__).info(
                        "pre_trade_subset_violation strategy=%s market=%s missing=%s",
                        ctx.strategy_name,
                        market_code,
                        missing,
                    )
                    return RejectionReason.GATE_UNIVERSE_NOT_SUBSET

    # 4. Market open (broker round-trip — most expensive).
    is_open = await broker.is_market_open()
    if not is_open:
        return RejectionReason.PRE_MARKET_CLOSED

    return None


# ============================================================================
# Persistence helpers (Task 5)
# ============================================================================
from collections.abc import Iterable as _Iterable  # noqa: E402
from datetime import date, datetime  # noqa: E402

from sqlalchemy import func as _sql_func  # noqa: E402
from sqlalchemy import select as _select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from tradingtool.models import Order as _OrderRow  # noqa: E402
from tradingtool.models import Position as _PositionRow  # noqa: E402
from tradingtool.models import Signal as _SignalRow  # noqa: E402
from tradingtool.models import Strategy as _StrategyRow  # noqa: E402


async def persist_signals(
    *,
    session: AsyncSession,
    signals: _Iterable[Signal],
    strategy_name: str,
    market_code: str,
    mode: Literal["paper", "live"],
    asof: date,
) -> None:
    """Bulk-insert one row per signal into `signals`."""
    for sig in signals:
        target: Decimal | None
        if isinstance(sig, TargetWeight):
            signal_type = "target_weight"
            target = Decimal(str(sig.weight))
            raw = {"kind": "target_weight", "ticker": sig.ticker, "weight": sig.weight}
        elif isinstance(sig, TargetShares):
            signal_type = "target_shares"
            target = Decimal(sig.qty)
            raw = {"kind": "target_shares", "ticker": sig.ticker, "qty": sig.qty}
        else:  # Exit
            signal_type = "exit"
            target = None
            raw = {"kind": "exit", "ticker": sig.ticker}
        session.add(
            _SignalRow(
                strategy_name=strategy_name,
                market_code=market_code,
                mode=mode,
                asof=asof,
                signal_type=signal_type,
                ticker=sig.ticker,
                target=target,
                raw=raw,
            )
        )


async def persist_orders(
    *,
    session: AsyncSession,
    orders: _Iterable[Order],
) -> list[Order]:
    """Insert orders and return them with `id` populated."""
    persisted: list[Order] = []
    for order in orders:
        row = _OrderRow(
            strategy_name=order.strategy_name,
            market_code=order.market_code,
            mode=order.mode,
            broker_order_id=order.broker_order_id,
            ticker=order.ticker,
            side=order.side,
            qty=order.qty,
            order_type=order.order_type,
            limit_price=order.limit_price,
            status=order.status,
            rejection_reason=order.rejection_reason,
            submitted_at=order.submitted_at,
            filled_at=order.filled_at,
        )
        session.add(row)
        await session.flush()
        persisted.append(order.model_copy(update={"id": row.id}))
    return persisted


async def update_order_status(
    *,
    session: AsyncSession,
    order_id: int,
    status: Literal["submitting", "open", "filled", "partial", "cancelled", "rejected", "failed"],
    broker_order_id: str | None = None,
    rejection_reason: str | None = None,
    submitted_at: datetime | None = None,
    filled_at: datetime | None = None,
) -> None:
    """Update one row in `orders`. Only non-None fields overwrite."""
    row = (await session.execute(_select(_OrderRow).where(_OrderRow.id == order_id))).scalar_one()
    row.status = status
    if broker_order_id is not None:
        row.broker_order_id = broker_order_id
    if rejection_reason is not None:
        row.rejection_reason = rejection_reason
    if submitted_at is not None:
        row.submitted_at = submitted_at
    if filled_at is not None:
        row.filled_at = filled_at
    await session.flush()


async def load_current_positions(
    *,
    session: AsyncSession,
    strategy_name: str,
    market_code: str,
    mode: Literal["paper", "live"],
) -> dict[str, Decimal]:
    """ticker → qty for the (strategy, market, mode) tuple."""
    stmt = _select(_PositionRow.ticker, _PositionRow.qty).where(
        _PositionRow.strategy_name == strategy_name,
        _PositionRow.market_code == market_code,
        _PositionRow.mode == mode,
    )
    rows = (await session.execute(stmt)).all()
    return {row[0]: row[1] for row in rows}


async def load_strategy_row(
    *,
    session: AsyncSession,
    strategy_name: str,
) -> _StrategyRow | None:
    """Return the Strategy ORM row, or None."""
    return (
        await session.execute(_select(_StrategyRow).where(_StrategyRow.name == strategy_name))
    ).scalar_one_or_none()


async def count_live_strategies(*, session: AsyncSession) -> int:
    """Number of rows in `strategies` with mode='live'."""
    stmt = _select(_sql_func.count()).select_from(_StrategyRow).where(_StrategyRow.mode == "live")
    result = await session.execute(stmt)
    return int(result.scalar_one())


# ============================================================================
# submit_orders — async broker submission (Task 6)
# ============================================================================
from datetime import UTC as _UTC  # noqa: E402

from tradingtool.clients.exceptions import BrokerError as _BrokerError  # noqa: E402


async def submit_orders(
    *,
    orders: _Iterable[Order],
    broker: BaseBroker,
    session: AsyncSession,
    ctx: PreTradeContext,
    settings: Settings,
    asof: date,
) -> list[Order]:
    """Submit each accepted order to the broker; return updated copies.

    Already-rejected orders (status='rejected') pass through unchanged.
    Accepted orders run the pre-trade gate; on failure, the row is marked
    `status='rejected'` with the gate's RejectionReason. On success, the
    broker call updates the row to `status='open'` (or `status='failed'`
    on broker error).
    """
    orders_list = list(orders)
    gate = await check_pre_trade(ctx=ctx, broker=broker, settings=settings, session=session)

    result: list[Order] = []
    seq_per_key: dict[tuple[str, str], int] = {}
    for order in orders_list:
        if order.status == "rejected":
            result.append(order)
            continue
        if order.id is None:
            raise ValueError(
                "submit_orders requires persisted orders (Order.id must be set); "
                "did you forget persist_orders before submit_orders?"
            )
        if gate is not None:
            await update_order_status(
                session=session,
                order_id=order.id,
                status="rejected",
                rejection_reason=gate.value,
            )
            result.append(
                order.model_copy(update={"status": "rejected", "rejection_reason": gate.value})
            )
            continue

        key = (order.ticker, order.side)
        seq = seq_per_key.get(key, 0)
        seq_per_key[key] = seq + 1
        client_order_id = (
            f"{ctx.strategy_name}-{asof.isoformat()}-{order.ticker}-{order.side}-{seq}"
        )
        try:
            broker_order_id = await broker.submit_order(
                ticker=order.ticker,
                side=order.side,
                qty=order.qty,
                order_type=order.order_type,
                limit_price=order.limit_price,
                client_order_id=client_order_id,
            )
        except _BrokerError as exc:
            await update_order_status(
                session=session,
                order_id=order.id,
                status="failed",
                rejection_reason=str(exc),
            )
            result.append(
                order.model_copy(update={"status": "failed", "rejection_reason": str(exc)})
            )
            logger.error(
                "submit_orders_failed strategy=%s order_id=%s ticker=%s reason=%s",
                ctx.strategy_name,
                order.id,
                order.ticker,
                exc,
            )
            continue

        submitted_at = datetime.now(_UTC)
        await update_order_status(
            session=session,
            order_id=order.id,
            status="open",
            broker_order_id=broker_order_id,
            submitted_at=submitted_at,
        )
        result.append(
            order.model_copy(
                update={
                    "status": "open",
                    "broker_order_id": broker_order_id,
                    "submitted_at": submitted_at,
                }
            )
        )
        logger.info(
            "submit_orders_ok strategy=%s order_id=%s ticker=%s broker_order_id=%s",
            ctx.strategy_name,
            order.id,
            order.ticker,
            broker_order_id,
        )
    return result


# ============================================================================
# execute_strategy_tick — orchestrator (Task 7)
# ============================================================================
from tradingtool.services import cash_ledger_service as _cash_ledger  # noqa: E402
from tradingtool.services.backtest.data_source import (  # noqa: E402
    MarketDataSource,
)
from tradingtool.strategies.base import BaseStrategy  # noqa: E402


async def execute_strategy_tick(
    *,
    strategy: BaseStrategy,
    asof: date,
    session: AsyncSession,
    broker: BaseBroker,
    market_data: MarketDataSource,
    settings: Settings,
    persist_as_name: str | None = None,
) -> list[Order]:
    """End-to-end strategy tick.

    `persist_as_name` overrides the persistence-side name for paper twins
    (the twin runs the parent's class but writes under its own row name).
    Defaults to `strategy.name`.
    """
    persist_name = persist_as_name or strategy.name
    strategy_row = await load_strategy_row(session=session, strategy_name=persist_name)
    if strategy_row is None:
        raise ValueError(
            f"strategy {persist_name!r} not onboarded — run `make onboard-strategies` first"
        )
    mode: Literal["paper", "live"] = strategy_row.mode  # type: ignore[assignment]
    if strategy_row.status == "halted":
        logger.info("execute_strategy_tick_skip_halted strategy=%s", persist_name)
        return []
    if len(strategy.markets) != 1:
        raise NotImplementedError(
            f"multi-market strategies not in v1 scope; got {strategy.markets}"
        )
    market_code = strategy.markets[0]

    positions = await load_current_positions(
        session=session,
        strategy_name=persist_name,
        market_code=market_code,
        mode=mode,
    )

    history = await market_data.history_window(
        asof=asof,
        tickers=list(strategy.universe),
        lookback=strategy.lookback_bars,
    )
    if len(history) < strategy.lookback_bars:
        logger.warning(
            "execute_strategy_tick_short_history strategy=%s asof=%s have=%d need=%d",
            persist_name,
            asof,
            len(history),
            strategy.lookback_bars,
        )
        return []

    positions_view = _positions_view_for_tick(
        positions=positions,
        history=history,
        market_code=market_code,
        mode=mode,
        strategy_name=persist_name,
    )

    signals = strategy.generate_signals(
        asof=asof,
        history=history,
        current_positions=positions_view,
    )

    await persist_signals(
        session=session,
        signals=signals,
        strategy_name=persist_name,
        market_code=market_code,
        mode=mode,
        asof=asof,
    )

    sizing_prices = _last_close_prices(history=history, tickers=list(strategy.universe))
    equity = _compute_equity(
        cash=strategy_row.capital_allocated,
        positions=positions,
        sizing_prices=sizing_prices,
    )
    ledger_cash = await _cash_ledger.get_cash_balance(session, strategy_name=persist_name)

    from tradingtool.services.quarantine_service import get_quarantined_set

    quarantined_tickers = await get_quarantined_set(session, strategy_name=persist_name)

    orders = signals_to_orders(
        signals=signals,
        current_positions=positions,
        equity=equity,
        cash=ledger_cash,
        sizing_prices=sizing_prices,
        risk_config=strategy.risk,
        strategy_name=persist_name,
        market_code=market_code,
        mode=mode,
        quarantined_tickers=quarantined_tickers,
    )
    persisted_orders = await persist_orders(session=session, orders=orders)

    ctx = PreTradeContext(
        strategy_name=persist_name,
        strategy_mode=mode,
        strategy_status=strategy_row.status,
        live_strategy_count=await count_live_strategies(session=session),
    )
    return await submit_orders(
        orders=persisted_orders,
        broker=broker,
        session=session,
        ctx=ctx,
        settings=settings,
        asof=asof,
    )


def _last_close_prices(*, history: Any, tickers: list[str]) -> dict[str, Decimal]:
    """Pull the last close for each ticker out of a wide MultiIndex history."""
    result: dict[str, Decimal] = {}
    for ticker in tickers:
        try:
            close = history[(ticker, "close")].iloc[-1]
        except (KeyError, IndexError):
            continue
        result[ticker] = Decimal(str(close))
    return result


def _compute_equity(
    *,
    cash: Decimal,
    positions: dict[str, Decimal],
    sizing_prices: dict[str, Decimal],
) -> Decimal:
    """Cash + mark-to-market positions.

    Raises ValueError if cash is zero — that indicates the strategy has
    not been properly onboarded with capital. Run
    `make onboard-strategies CAPITAL=10000` or promote the strategy to
    live before invoking the execution engine.
    """
    if cash == Decimal("0"):
        raise ValueError(
            "strategy_not_initialized: cash is 0. "
            "Run `make onboard-strategies CAPITAL=10000` or promote the "
            "strategy to live before invoking the execution engine."
        )
    equity = cash
    for ticker, qty in positions.items():
        price = sizing_prices.get(ticker, Decimal("0"))
        equity += qty * price
    return equity


def _positions_view_for_tick(
    *,
    positions: dict[str, Decimal],
    history: Any,
    market_code: str,
    mode: Literal["paper", "live"],
    strategy_name: str,
) -> dict[str, Any]:
    """Build the dict[ticker → Position] the strategy sees."""
    from tradingtool.schemas import Position

    result: dict[str, Position] = {}
    for ticker, qty in positions.items():
        try:
            close = history[(ticker, "close")].iloc[-1]
        except (KeyError, IndexError):
            close = Decimal("0")
        price = Decimal(str(close))
        result[ticker] = Position(
            strategy_name=strategy_name,
            market_code=market_code,
            mode=mode,
            ticker=ticker,
            qty=qty,
            avg_cost=price,
            last_price=price,
            market_value=qty * price,
            currency="USD",
            updated_at=None,
        )
    return result
