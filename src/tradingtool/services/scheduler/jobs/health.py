"""pre_open_health_check_job — broker reachability + sanity check before market open.

Probes the configured broker(s) right before market open. On failure (e.g.,
auth lapsed, network out), the system kill switch engages so live orders can't
fire on a half-broken connection.
"""

from __future__ import annotations

import logging
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.clients.brokers.alpaca import AlpacaBroker
from tradingtool.clients.brokers.base import BaseBroker
from tradingtool.db import get_session
from tradingtool.services.system_kill_switch import (
    engage_live_kill_switch,
    is_live_kill_engaged,
)
from tradingtool.settings import Settings, get_settings

logger = logging.getLogger(__name__)


async def pre_open_health_check_job(
    *,
    session: AsyncSession | None = None,
    broker_factory: object = None,
    settings: Settings | None = None,
) -> bool:
    """Return True when broker(s) are reachable. Engages the live kill switch
    on failure so live orders can't fire while the broker is unreachable."""
    s = settings or get_settings()
    if session is not None:
        return await _run(session=session, broker_factory=broker_factory, settings=s)
    async with get_session() as new_session:
        ok = await _run(session=new_session, broker_factory=broker_factory, settings=s)
        await new_session.commit()
        return ok


def _default_factory(settings: Settings) -> object:
    def _make(mode: Literal["paper", "live"]) -> BaseBroker:
        return AlpacaBroker(mode=mode, settings=settings)

    return _make


async def _run(
    *,
    session: AsyncSession,
    broker_factory: object,
    settings: Settings,
) -> bool:
    from tradingtool.services import runtime_settings_service as _rss

    factory = broker_factory or _default_factory(settings)
    mode: Literal["live"] = "live"
    broker = factory(mode)  # type: ignore[operator]
    try:
        try:
            is_open = await broker.is_market_open()
        except Exception as exc:  # broker error — engage kill switch if live trading is on
            logger.error("pre_open_health_check_failed mode=%s exc=%r", mode, exc)
            live_enabled = await _rss.get_live_trading_enabled(session)
            if live_enabled and not await is_live_kill_engaged(session=session):
                await engage_live_kill_switch(
                    session=session,
                    reason=f"pre_open_health_check probe failed: {type(exc).__name__}",
                )
            return False
        finally:
            await broker.close()
        logger.info("pre_open_health_check_ok mode=%s market_open=%s", mode, is_open)
        return True
    except Exception:
        return False
