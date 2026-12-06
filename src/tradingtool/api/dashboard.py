"""GET /dashboard/summary — single-shot aggregator for the home page."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.schemas.dashboard import DashboardSummary
from tradingtool.services.dashboard_service import get_dashboard_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

SessionDep = Annotated[AsyncSession, Depends(get_session_dep)]


@router.get("/summary", response_model=DashboardSummary)
async def dashboard_summary(
    session: SessionDep,
    days: int = Query(default=30, ge=1, le=365),
) -> DashboardSummary:
    return await get_dashboard_summary(session=session, window_days=days)
