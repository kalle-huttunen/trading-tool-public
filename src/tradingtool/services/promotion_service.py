"""Promotion service — paper → live with audit + paper-twin auto-spawn.

Layers:
  1. Value objects: CriterionResult, CriteriaEvaluation
  2. Per-criterion evaluators (pure functions on numbers)
  3. evaluate_promotion_criteria — DB queries + criterion glue (Task 2)
  4. promote_strategy — atomic INSERT log + UPDATE mode + INSERT twin (Task 3)
  5. demote_strategy — operator-driven live → paper (Task 4)
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import func as _func
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import BacktestRun as _BacktestRunRow
from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.services.backtest.metrics import (
    max_drawdown,
    sharpe_ratio,
)
from tradingtool.services.backtest.result import EquityPoint
from tradingtool.strategies import get_strategy
from tradingtool.strategies.base import PromotionCriteria

logger = logging.getLogger(__name__)


class CriterionResult(BaseModel):
    """One criterion's outcome. `actual=None` + `passed=False` means
    "couldn't evaluate" (e.g., no backtest run available)."""

    model_config = ConfigDict(frozen=True)

    name: str
    threshold: float | int
    actual: float | int | None
    passed: bool
    reason: str | None = None


class CriteriaEvaluation(BaseModel):
    """Full evaluation of a strategy's PromotionCriteria."""

    model_config = ConfigDict(frozen=True)

    strategy_name: str
    evaluated_at_asof: date
    criteria: list[CriterionResult]

    @property
    def all_passed(self) -> bool:
        return all(c.passed for c in self.criteria)


def _evaluate_paper_days(*, actual_days: int, criteria: PromotionCriteria) -> CriterionResult:
    return CriterionResult(
        name="min_paper_days",
        threshold=criteria.min_paper_days,
        actual=actual_days,
        passed=actual_days >= criteria.min_paper_days,
    )


def _evaluate_sharpe(
    *, actual_sharpe: float | None, criteria: PromotionCriteria
) -> CriterionResult:
    if actual_sharpe is None:
        return CriterionResult(
            name="min_sharpe",
            threshold=criteria.min_sharpe,
            actual=None,
            passed=False,
            reason="insufficient daily returns to compute Sharpe",
        )
    return CriterionResult(
        name="min_sharpe",
        threshold=criteria.min_sharpe,
        actual=actual_sharpe,
        passed=actual_sharpe >= criteria.min_sharpe,
    )


def _evaluate_max_drawdown(
    *, actual_drawdown: float | None, criteria: PromotionCriteria
) -> CriterionResult:
    """`max_drawdown` is a magnitude cap; actual_drawdown is signed (negative)."""
    if actual_drawdown is None:
        return CriterionResult(
            name="max_drawdown",
            threshold=criteria.max_drawdown,
            actual=None,
            passed=False,
            reason="insufficient equity history to compute drawdown",
        )
    return CriterionResult(
        name="max_drawdown",
        threshold=criteria.max_drawdown,
        actual=actual_drawdown,
        passed=abs(actual_drawdown) <= criteria.max_drawdown,
    )


def _evaluate_signal_match(
    *, actual_match: float | None, criteria: PromotionCriteria
) -> CriterionResult:
    if actual_match is None:
        return CriterionResult(
            name="min_signal_match",
            threshold=criteria.min_signal_match,
            actual=None,
            passed=False,
            reason="no backtest run available for comparison",
        )
    return CriterionResult(
        name="min_signal_match",
        threshold=criteria.min_signal_match,
        actual=actual_match,
        passed=actual_match >= criteria.min_signal_match,
    )


def _evaluate_pnl_drift(
    *, actual_drift: float | None, criteria: PromotionCriteria
) -> CriterionResult:
    if actual_drift is None:
        return CriterionResult(
            name="max_paper_vs_backtest_pnl_drift",
            threshold=criteria.max_paper_vs_backtest_pnl_drift,
            actual=None,
            passed=False,
            reason="no overlapping backtest + paper window",
        )
    return CriterionResult(
        name="max_paper_vs_backtest_pnl_drift",
        threshold=criteria.max_paper_vs_backtest_pnl_drift,
        actual=actual_drift,
        passed=abs(actual_drift) <= criteria.max_paper_vs_backtest_pnl_drift,
    )


async def evaluate_promotion_criteria(
    *,
    session: AsyncSession,
    strategy_name: str,
    asof: date | None = None,
) -> CriteriaEvaluation:
    """Evaluate every criterion for `strategy_name` against current DB state."""
    cls = get_strategy(strategy_name)
    criteria = cls.promotion_criteria

    days_stmt = (
        select(_func.count(_func.distinct(_SnapRow.asof)))
        .where(_SnapRow.strategy_name == strategy_name)
        .where(_SnapRow.mode == "paper")
    )
    paper_days = int((await session.execute(days_stmt)).scalar_one() or 0)

    snap_stmt = (
        select(_SnapRow)
        .where(_SnapRow.strategy_name == strategy_name)
        .where(_SnapRow.mode == "paper")
        .order_by(_SnapRow.asof)
    )
    snaps = list((await session.execute(snap_stmt)).scalars().all())
    equity_curve = [
        EquityPoint(
            asof=s.asof,
            equity=s.equity,
            cash=s.cash,
            pnl_day=s.pnl_day,
            pnl_cum=s.pnl_cumulative,
            drawdown=float(s.drawdown),
        )
        for s in snaps
    ]
    sharpe: float | None = sharpe_ratio(equity_curve) if len(equity_curve) >= 2 else None
    mdd: float | None = max_drawdown(equity_curve) if len(equity_curve) >= 2 else None

    bt_stmt = (
        select(_BacktestRunRow)
        .where(_BacktestRunRow.strategy_name == strategy_name)
        .order_by(_BacktestRunRow.run_at.desc())
        .limit(1)
    )
    latest_backtest = (await session.execute(bt_stmt)).scalar_one_or_none()
    signal_match = await _compute_signal_match(
        session=session, strategy_name=strategy_name, backtest=latest_backtest
    )
    pnl_drift = _compute_pnl_drift(equity_curve=equity_curve, backtest=latest_backtest)

    evaluated_asof = asof or (snaps[-1].asof if snaps else date.today())
    return CriteriaEvaluation(
        strategy_name=strategy_name,
        evaluated_at_asof=evaluated_asof,
        criteria=[
            _evaluate_paper_days(actual_days=paper_days, criteria=criteria),
            _evaluate_sharpe(actual_sharpe=sharpe, criteria=criteria),
            _evaluate_max_drawdown(actual_drawdown=mdd, criteria=criteria),
            _evaluate_signal_match(actual_match=signal_match, criteria=criteria),
            _evaluate_pnl_drift(actual_drift=pnl_drift, criteria=criteria),
        ],
    )


async def _compute_signal_match(
    *,
    session: AsyncSession,
    strategy_name: str,
    backtest: _BacktestRunRow | None,
) -> float | None:
    """Fraction of backtest trade dates with a paper signal on the same day."""
    if backtest is None:
        return None
    trades = backtest.summary.get("trades") or []
    if not trades:
        return None
    backtest_trade_dates = {t.get("entry_date") for t in trades if t.get("entry_date")}
    if not backtest_trade_dates:
        return None
    from tradingtool.models import Signal as _SigRow

    sig_stmt = (
        select(_func.distinct(_SigRow.asof))
        .where(_SigRow.strategy_name == strategy_name)
        .where(_SigRow.mode == "paper")
    )
    paper_signal_dates = {d.isoformat() for d in (await session.execute(sig_stmt)).scalars().all()}
    matches = sum(1 for d in backtest_trade_dates if d in paper_signal_dates)
    return matches / len(backtest_trade_dates)


def _compute_pnl_drift(
    *,
    equity_curve: list[EquityPoint],
    backtest: _BacktestRunRow | None,
) -> float | None:
    """Relative PnL drift between paper and backtest over the overlap window."""
    if backtest is None or not equity_curve:
        return None
    backtest_summary = backtest.summary.get("summary") or {}
    backtest_total_return = backtest_summary.get("total_return")
    if backtest_total_return is None:
        return None
    paper_initial = float(equity_curve[0].equity)
    paper_final = float(equity_curve[-1].equity)
    if paper_initial == 0:
        return None
    paper_total_return = (paper_final / paper_initial) - 1.0
    backtest_return_float = float(backtest_total_return)
    if backtest_return_float == 0:
        return paper_total_return
    return (paper_total_return - backtest_return_float) / abs(backtest_return_float)


# ============================================================================
# Promotion service (Task 3)
# ============================================================================
from tradingtool.models import Strategy as _StrategyRow  # noqa: E402
from tradingtool.models import StrategyPromotionLog as _PromotionLog  # noqa: E402
from tradingtool.services import cash_ledger_service as _cash_ledger  # noqa: E402


class PromotionError(Exception):
    """Base class for promotion-flow failures."""


class PromotionCriteriaNotMet(PromotionError):  # noqa: N818 -- state-descriptive name
    """At least one PromotionCriteria check failed."""

    def __init__(self, evaluation: CriteriaEvaluation) -> None:
        self.evaluation = evaluation
        failing = [c.name for c in evaluation.criteria if not c.passed]
        super().__init__(f"strategy {evaluation.strategy_name!r} failed: {failing}")


async def promote_strategy(
    *,
    session: AsyncSession,
    strategy_name: str,
    capital_eur: Decimal,
    performed_by: str,
    force: bool = False,
) -> None:
    """Promote `strategy_name` from paper to live.

    Atomic: writes the promotion log + flips mode + spawns paper twin in
    one DB transaction. The caller commits after this returns.
    """
    row_stmt = select(_StrategyRow).where(_StrategyRow.name == strategy_name)
    strategy_row = (await session.execute(row_stmt)).scalar_one_or_none()
    if strategy_row is None:
        raise PromotionError(f"strategy {strategy_name!r} not found in DB")
    if strategy_row.mode == "live":
        raise PromotionError(f"strategy {strategy_name!r} is already live")

    try:
        cls = get_strategy(strategy_name)
    except KeyError as exc:
        raise PromotionError(
            f"strategy {strategy_name!r} has a DB row but no registered class"
        ) from exc

    evaluation = await evaluate_promotion_criteria(session=session, strategy_name=strategy_name)
    if not force and not evaluation.all_passed:
        raise PromotionCriteriaNotMet(evaluation)

    twin_name = f"{strategy_name}_paper_twin"
    existing_twin = (
        await session.execute(select(_StrategyRow).where(_StrategyRow.name == twin_name))
    ).scalar_one_or_none()
    if existing_twin is not None:
        raise PromotionError(
            f"twin {twin_name!r} already exists — was this strategy previously promoted?"
        )

    session.add(
        _PromotionLog(
            strategy_name=strategy_name,
            from_mode=strategy_row.mode,
            to_mode="live",
            capital=capital_eur,
            capital_currency="EUR",
            criteria_snapshot=evaluation.model_dump(mode="json"),
            performed_by=performed_by,
        )
    )
    strategy_row.mode = "live"
    strategy_row.capital_allocated = capital_eur

    session.add(
        _StrategyRow(
            name=twin_name,
            markets=strategy_row.markets,
            mode="paper",
            status="enabled",
            capital_allocated=capital_eur,
            capital_currency=strategy_row.capital_currency,
            config={},
            promotion_criteria=cls.promotion_criteria.model_dump(),
        )
    )

    # Flush now so both rows exist before the cash UPDATE statements below.
    await session.flush()

    # Source strategy: paper cash was non-zero; hard-reset to new live capital.
    await _cash_ledger.reset_cash_anchor(
        session,
        strategy_name=strategy_name,
        capital=capital_eur,
    )
    # Paper twin: just inserted with cash_balance=0; idempotent init is correct.
    await _cash_ledger.initialize_cash(
        session,
        strategy_name=twin_name,
        capital=capital_eur,
    )

    await session.flush()
    logger.info(
        "promotion_ok strategy=%s capital=%s performed_by=%s",
        strategy_name,
        capital_eur,
        performed_by,
    )


async def demote_strategy(
    *,
    session: AsyncSession,
    strategy_name: str,
    performed_by: str,
    reason: str,
    close_positions: bool = False,
) -> int:
    """Live → paper. Operator-driven.

    `close_positions=True` zeros out every live position for this strategy.
    Returns the number of positions zeroed (0 if `close_positions=False`).
    Positions are mutated in this session — caller commits.
    """
    from tradingtool.models import Position as _PositionRow

    row_stmt = select(_StrategyRow).where(_StrategyRow.name == strategy_name)
    strategy_row = (await session.execute(row_stmt)).scalar_one_or_none()
    if strategy_row is None:
        raise PromotionError(f"strategy {strategy_name!r} not found")
    if strategy_row.mode != "live":
        raise PromotionError(f"strategy {strategy_name!r} is not live (mode={strategy_row.mode!r})")

    closed = 0
    if close_positions:
        pos_stmt = (
            select(_PositionRow)
            .where(_PositionRow.strategy_name == strategy_name)
            .where(_PositionRow.mode == "live")
        )
        positions = (await session.execute(pos_stmt)).scalars().all()
        for p in positions:
            if p.qty != 0:
                p.qty = Decimal("0")
                p.market_value = Decimal("0")
                closed += 1

    session.add(
        _PromotionLog(
            strategy_name=strategy_name,
            from_mode="live",
            to_mode="paper",
            capital=strategy_row.capital_allocated,
            capital_currency=strategy_row.capital_currency,
            criteria_snapshot={"reason": reason, "positions_closed": closed},
            performed_by=performed_by,
        )
    )
    strategy_row.mode = "paper"
    await session.flush()
    logger.info(
        "demotion_ok strategy=%s performed_by=%s reason=%s closed=%d",
        strategy_name,
        performed_by,
        reason,
        closed,
    )
    return closed
