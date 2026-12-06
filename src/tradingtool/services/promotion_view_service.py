"""promotion_view_service — read aggregators for /promotion."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import DailySnapshot as _SnapRow
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.models import StrategyPromotionLog as _LogRow
from tradingtool.schemas.promotion import PromotionCandidate, PromotionLogEntry
from tradingtool.schemas.strategies import (
    StrategyCriteriaResponse,
    StrategyCriterionResult,
)
from tradingtool.services.promotion_service import evaluate_promotion_criteria
from tradingtool.strategies import resolve_strategy_class

_WINDOW_DAYS = 30


async def list_promotion_candidates(*, session: AsyncSession) -> list[PromotionCandidate]:
    """Paper strategies that aren't `*_paper_twin` rows, evaluated against criteria."""
    stmt = select(_StrategyRow).where(_StrategyRow.mode == "paper").order_by(_StrategyRow.name)
    rows = list((await session.execute(stmt)).scalars().all())
    candidates: list[PromotionCandidate] = []
    today = datetime.now(UTC).date()
    window_start = today - timedelta(days=_WINDOW_DAYS)
    for s in rows:
        if s.name.endswith("_paper_twin"):
            continue
        try:
            resolve_strategy_class(s.name)
        except KeyError:
            continue
        evaluation = await evaluate_promotion_criteria(session=session, strategy_name=s.name)
        pnl_30d, pnl_all_time = await _paper_pnl(
            session=session, strategy_name=s.name, window_start=window_start
        )
        candidates.append(
            PromotionCandidate(
                name=s.name,
                markets=list(s.markets or []),
                capital_allocated=s.capital_allocated,
                capital_currency=s.capital_currency,
                pnl_30d=pnl_30d,
                pnl_all_time=pnl_all_time,
                criteria=StrategyCriteriaResponse(
                    strategy_name=evaluation.strategy_name,
                    evaluated_at_asof=evaluation.evaluated_at_asof,
                    all_passed=evaluation.all_passed,
                    criteria=[
                        StrategyCriterionResult(
                            name=c.name,
                            threshold=c.threshold,
                            actual=c.actual,
                            passed=c.passed,
                            reason=c.reason,
                        )
                        for c in evaluation.criteria
                    ],
                ),
            )
        )
    return candidates


async def _paper_pnl(
    *,
    session: AsyncSession,
    strategy_name: str,
    window_start: object,
) -> tuple[Decimal | None, Decimal | None]:
    snap_stmt = (
        select(_SnapRow)
        .where(_SnapRow.strategy_name == strategy_name)
        .where(_SnapRow.mode == "paper")
        .order_by(_SnapRow.asof)
    )
    snaps = list((await session.execute(snap_stmt)).scalars().all())
    if not snaps:
        return None, None
    latest = snaps[-1]
    first = snaps[0]
    pnl_all_time: Decimal | None = latest.equity - first.equity
    pnl_30d: Decimal | None = None
    in_window = [s for s in snaps if s.asof >= window_start]  # type: ignore[operator]
    if in_window:
        pnl_30d = latest.equity - in_window[0].equity
    return pnl_30d, pnl_all_time


async def get_promotion_log(*, session: AsyncSession, limit: int = 20) -> list[PromotionLogEntry]:
    stmt = select(_LogRow).order_by(_LogRow.at.desc()).limit(limit)
    rows = list((await session.execute(stmt)).scalars().all())
    return [
        PromotionLogEntry(
            id=r.id,
            strategy_name=r.strategy_name,
            from_mode=r.from_mode,
            to_mode=r.to_mode,
            capital=r.capital,
            capital_currency=r.capital_currency,
            performed_by=r.performed_by,
            at=r.at,
        )
        for r in rows
    ]
