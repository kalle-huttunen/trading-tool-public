"""/strategies/* — list + per-strategy reads + halt/unhalt actions."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.schemas.quarantine import (
    QuarantineListResponse,
)
from tradingtool.schemas.quarantine import (
    TickerQuarantine as TickerQuarantineSchema,
)
from tradingtool.schemas.strategies import (
    HaltStrategyRequest,
    StrategyActivityItem,
    StrategyCriteriaResponse,
    StrategyDetail,
    StrategyDriftResponse,
    StrategyEquityOverlay,
    StrategyListItem,
    StrategyPositionRow,
    UnhaltStrategyRequest,
)
from tradingtool.services import quarantine_service as _qs
from tradingtool.services.strategies_service import (
    StrategyNotFound,
    StrategyStateError,
    get_strategy_activity,
    get_strategy_criteria,
    get_strategy_detail,
    get_strategy_drift,
    get_strategy_equity,
    get_strategy_positions,
    halt_strategy,
    list_strategies,
    unhalt_strategy,
)

router = APIRouter(prefix="/strategies", tags=["strategies"])

SessionDep = Annotated[AsyncSession, Depends(get_session_dep)]


@router.get("", response_model=list[StrategyListItem])
async def strategies_index(session: SessionDep) -> list[StrategyListItem]:
    return await list_strategies(session=session)


@router.get("/{strategy_name}", response_model=StrategyDetail)
async def strategy_detail(strategy_name: str, session: SessionDep) -> StrategyDetail:
    try:
        return await get_strategy_detail(session=session, strategy_name=strategy_name)
    except StrategyNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{strategy_name}/equity", response_model=StrategyEquityOverlay)
async def strategy_equity(strategy_name: str, session: SessionDep) -> StrategyEquityOverlay:
    return await get_strategy_equity(session=session, strategy_name=strategy_name)


@router.get("/{strategy_name}/drift", response_model=StrategyDriftResponse)
async def strategy_drift(strategy_name: str, session: SessionDep) -> StrategyDriftResponse:
    try:
        return await get_strategy_drift(session=session, strategy_name=strategy_name)
    except StrategyNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StrategyStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{strategy_name}/positions", response_model=list[StrategyPositionRow])
async def strategy_positions(strategy_name: str, session: SessionDep) -> list[StrategyPositionRow]:
    return await get_strategy_positions(session=session, strategy_name=strategy_name)


@router.get("/{strategy_name}/activity", response_model=list[StrategyActivityItem])
async def strategy_activity(strategy_name: str, session: SessionDep) -> list[StrategyActivityItem]:
    return await get_strategy_activity(session=session, strategy_name=strategy_name)


@router.get("/{strategy_name}/criteria", response_model=StrategyCriteriaResponse)
async def strategy_criteria(strategy_name: str, session: SessionDep) -> StrategyCriteriaResponse:
    try:
        return await get_strategy_criteria(session=session, strategy_name=strategy_name)
    except StrategyNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{strategy_name}/quarantines", response_model=QuarantineListResponse)
async def get_strategy_quarantines(
    strategy_name: str, session: SessionDep
) -> QuarantineListResponse:
    rows = await _qs.list_active(session, strategy_name=strategy_name)
    return QuarantineListResponse(
        items=[
            TickerQuarantineSchema(
                id=row.id,
                strategy_name=row.strategy_name,
                ticker=row.ticker,
                started_at=row.started_at,
                expires_at=row.expires_at,
                source=row.source,
                reason=row.reason,
                news_event_id=row.news_event_id,
            )
            for row in rows
        ]
    )


@router.post("/{strategy_name}/halt", status_code=status.HTTP_204_NO_CONTENT)
async def strategy_halt(strategy_name: str, body: HaltStrategyRequest, session: SessionDep) -> None:
    try:
        await halt_strategy(
            session=session,
            strategy_name=strategy_name,
            reason=body.reason,
            by=body.by,
        )
    except StrategyNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StrategyStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{strategy_name}/unhalt", status_code=status.HTTP_204_NO_CONTENT)
async def strategy_unhalt(
    strategy_name: str, body: UnhaltStrategyRequest, session: SessionDep
) -> None:
    try:
        await unhalt_strategy(session=session, strategy_name=strategy_name, by=body.by)
    except StrategyNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except StrategyStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
