"""Liveness + readiness check.

`/health` returns 200 with a JSON body describing app status, env mode,
and (when available) database reachability.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session, get_session_dep
from tradingtool.services import runtime_settings_service
from tradingtool.settings import get_settings

router = APIRouter(tags=["health"])

SessionDep = Annotated[AsyncSession, Depends(get_session_dep)]


class HealthResponse(BaseModel):
    status: str
    live_trading_enabled: bool
    live_kill_engaged: bool = False
    live_kill_reason: str | None = None
    reporting_currency: str
    database: str  # "ok" | "unreachable: <reason>"


@router.get("/health", response_model=HealthResponse)
async def health(session: SessionDep) -> HealthResponse:
    settings = get_settings()
    db_status = "ok"
    try:
        async with get_session() as s:
            result = await s.execute(text("SELECT 1"))
            _ = result.scalar()
    except Exception as exc:  # pragma: no cover — surfaced via the response
        db_status = f"unreachable: {type(exc).__name__}: {exc}"

    # Read the effective live-trading flag through the service. The service
    # falls back to the env-cached value if no DB row exists; if the DB itself
    # is unreachable, fall back to the env value here so /health still returns
    # a structured body instead of HTTP 500 (the readiness-probe contract).
    try:
        live = await runtime_settings_service.get_live_trading_enabled(session)
        kill_engaged = await runtime_settings_service.get_live_kill_engaged(session)
        kill_reason = await runtime_settings_service.get_live_kill_reason(session)
    except Exception:
        live = settings.live_trading_enabled
        kill_engaged = False
        kill_reason = None

    return HealthResponse(
        status="ok",
        live_trading_enabled=live,
        live_kill_engaged=kill_engaged,
        live_kill_reason=kill_reason,
        reporting_currency=settings.reporting_currency,
        database=db_status,
    )
