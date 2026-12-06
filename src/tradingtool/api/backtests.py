"""/backtests/* — list + detail + run."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.models import BacktestRun as _RunRow
from tradingtool.schemas.backtests import (
    BacktestRunDetail,
    BacktestRunSummary,
    RunBacktestRequest,
)
from tradingtool.services.backtest.data_source import DBMarketDataSource
from tradingtool.services.backtest.engine import run_backtest
from tradingtool.services.backtest.persistence import save_backtest_result
from tradingtool.strategies import resolve_strategy_class

router = APIRouter(prefix="/backtests", tags=["backtests"])

SessionDep = Annotated[AsyncSession, Depends(get_session_dep)]


def _to_summary(row: _RunRow) -> BacktestRunSummary:
    summary_blob = (row.summary or {}).get("summary") or {}
    total_return = summary_blob.get("total_return")
    sharpe = summary_blob.get("sharpe")
    max_dd = summary_blob.get("max_drawdown")
    return BacktestRunSummary(
        id=row.id,
        strategy_name=row.strategy_name,
        start_date=row.start_date,
        end_date=row.end_date,
        initial_equity=row.initial_equity,
        run_at=row.run_at,
        total_return=float(total_return) if total_return is not None else None,
        sharpe=float(sharpe) if sharpe is not None else None,
        max_drawdown=float(max_dd) if max_dd is not None else None,
    )


@router.get("", response_model=list[BacktestRunSummary])
async def backtests_index(
    session: SessionDep,
    strategy_name: str | None = Query(default=None),
) -> list[BacktestRunSummary]:
    stmt = select(_RunRow).order_by(_RunRow.run_at.desc())
    if strategy_name is not None:
        stmt = stmt.where(_RunRow.strategy_name == strategy_name)
    rows = list((await session.execute(stmt)).scalars().all())
    return [_to_summary(r) for r in rows]


@router.get("/{run_id}", response_model=BacktestRunDetail)
async def backtest_detail(run_id: int, session: SessionDep) -> BacktestRunDetail:
    row = (await session.execute(select(_RunRow).where(_RunRow.id == run_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"backtest {run_id} not found")
    return BacktestRunDetail(
        id=row.id,
        strategy_name=row.strategy_name,
        start_date=row.start_date,
        end_date=row.end_date,
        initial_equity=row.initial_equity,
        run_at=row.run_at,
        equity_curve=row.equity_curve,
        summary=row.summary,
    )


@router.post("", response_model=BacktestRunSummary, status_code=status.HTTP_201_CREATED)
async def run_backtest_endpoint(
    body: RunBacktestRequest, session: SessionDep
) -> BacktestRunSummary:
    try:
        cls = resolve_strategy_class(body.strategy_name)
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail=f"strategy {body.strategy_name!r} not registered"
        ) from exc
    strategy = cls()
    result = await run_backtest(
        strategy=strategy,
        start=body.start_date,
        end=body.end_date,
        initial_equity=body.initial_equity,
        market_data=DBMarketDataSource(session=session),
        slippage_bps=body.slippage_bps,
        commission_per_share=body.commission_per_share,
    )
    new_id = await save_backtest_result(session=session, result=result)
    row = (await session.execute(select(_RunRow).where(_RunRow.id == new_id))).scalar_one()
    return _to_summary(row)
