"""/promotion/* — candidate list + promotion action + log."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.schemas.promotion import (
    PromoteRequest,
    PromotionCandidate,
    PromotionLogEntry,
)
from tradingtool.services.promotion_service import (
    PromotionCriteriaNotMet,
    PromotionError,
    promote_strategy,
)
from tradingtool.services.promotion_view_service import (
    get_promotion_log,
    list_promotion_candidates,
)

router = APIRouter(prefix="/promotion", tags=["promotion"])

SessionDep = Annotated[AsyncSession, Depends(get_session_dep)]


@router.get("/candidates", response_model=list[PromotionCandidate])
async def candidates(session: SessionDep) -> list[PromotionCandidate]:
    return await list_promotion_candidates(session=session)


@router.get("/log", response_model=list[PromotionLogEntry])
async def log(session: SessionDep) -> list[PromotionLogEntry]:
    return await get_promotion_log(session=session)


@router.post("/{strategy_name}", status_code=status.HTTP_204_NO_CONTENT)
async def promote(strategy_name: str, body: PromoteRequest, session: SessionDep) -> None:
    try:
        await promote_strategy(
            session=session,
            strategy_name=strategy_name,
            capital_eur=body.capital_eur,
            performed_by=body.by,
            force=body.force,
        )
    except PromotionCriteriaNotMet as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "criteria_not_met",
                "failing": [c.name for c in exc.evaluation.criteria if not c.passed],
            },
        ) from exc
    except PromotionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
