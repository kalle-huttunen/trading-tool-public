"""/universe, /markets, /settings — read-only admin surface."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.db import get_session_dep
from tradingtool.models import Market as _MarketRow
from tradingtool.models import MarketDataDaily as _BarRow
from tradingtool.models import MarketUniverseHistory as _UniverseHistoryRow
from tradingtool.models import Strategy as _StrategyRow
from tradingtool.models import SystemSettingHistory as _HistoryRow
from tradingtool.schemas.system import (
    AddTickerRequest,
    AddTickerResponse,
    MarketRow,
    RemoveTickerRequest,
    RemoveTickerResponse,
    SettingHistoryEntry,
    SettingsHistoryResponse,
    SettingsResponse,
    SettingValue,
    UniverseEntry,
    UniverseHistoryEntry,
    UniverseHistoryResponse,
    UniverseResponse,
    UpdateSettingRequest,
    UpdateSettingResponse,
)
from tradingtool.services import market_universe_service as universe_svc
from tradingtool.services import runtime_settings_service as runtime_settings
from tradingtool.services.fx_service import get_fx_rate
from tradingtool.settings import get_settings

if TYPE_CHECKING:
    from tradingtool.clients.brokers.base import BaseBroker

router = APIRouter(tags=["system"])

_HISTORY_DEFAULT_LIMIT = 50
_HISTORY_MAX_LIMIT = 200

SessionDep = Annotated[AsyncSession, Depends(get_session_dep)]


def _make_broker() -> BaseBroker:
    """Factory seam — overridable in tests via monkeypatch."""
    from tradingtool.clients.brokers.alpaca import AlpacaBroker

    return AlpacaBroker(mode="paper", settings=get_settings())


@router.get("/universe/{market_code}", response_model=UniverseResponse)
async def universe(market_code: str, session: SessionDep) -> UniverseResponse:
    market_stmt = select(_MarketRow).where(_MarketRow.code == market_code)
    if (await session.execute(market_stmt)).scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail=f"market {market_code!r} unknown")
    rows = await universe_svc.list_universe(session, market_code)
    return UniverseResponse(
        market=market_code,
        tickers=[
            UniverseEntry(
                ticker=r.ticker,
                last_ingest_at=r.last_ingest_at,
                bar_count=r.bar_count,
                used_by=r.used_by,
                allow_remove=r.allow_remove,
            )
            for r in rows
        ],
    )


@router.post(
    "/universe/{market_code}/tickers",
    response_model=AddTickerResponse,
)
async def add_universe_ticker(
    market_code: str,
    body: AddTickerRequest,
    session: SessionDep,
) -> AddTickerResponse:
    s = get_settings()
    skip_probe = s.skip_broker_probe
    broker = _make_broker()
    try:
        try:
            change = await universe_svc.add_ticker(
                session,
                market_code=market_code,
                ticker=body.ticker.upper(),
                changed_by=body.changed_by,
                reason=body.reason,
                broker=broker,
                skip_broker_probe=skip_probe,
            )
        except ValueError as exc:
            msg = str(exc)
            if msg.startswith("market_unknown"):
                raise HTTPException(status_code=400, detail="market_unknown") from exc
            if "ticker_already_in_universe" in msg:
                raise HTTPException(status_code=409, detail="ticker_already_in_universe") from exc
            if any(
                tag in msg
                for tag in (
                    "ticker_invalid_format",
                    "ticker_not_found",
                    "ticker_inactive",
                    "ticker_not_tradable",
                )
            ):
                raise HTTPException(status_code=422, detail=msg) from exc
            raise HTTPException(status_code=422, detail=msg) from exc
    finally:
        await broker.close()

    await session.commit()

    rich = await universe_svc.list_universe(session, market_code)
    matched = next(r for r in rich if r.ticker == body.ticker.upper())
    entry = UniverseEntry(
        ticker=matched.ticker,
        last_ingest_at=matched.last_ingest_at,
        bar_count=matched.bar_count,
        used_by=matched.used_by,
        allow_remove=matched.allow_remove,
    )
    return AddTickerResponse(
        ticker=entry,
        history_entry=UniverseHistoryEntry(
            id=change.history_entry.id,
            market_code=change.history_entry.market_code,
            ticker=change.history_entry.ticker,
            action="add",
            changed_at=change.history_entry.changed_at,
            changed_by=change.history_entry.changed_by,
            reason=change.history_entry.reason,
        ),
    )


@router.delete(
    "/universe/{market_code}/tickers/{ticker}",
    response_model=RemoveTickerResponse,
)
async def remove_universe_ticker(
    market_code: str,
    ticker: str,
    body: RemoveTickerRequest,
    session: SessionDep,
) -> RemoveTickerResponse:
    from tradingtool.services.market_universe_service import (
        UniverseRemoveConflictError,
    )

    try:
        change = await universe_svc.remove_ticker(
            session,
            market_code=market_code,
            ticker=ticker.upper(),
            changed_by=body.changed_by,
            reason=body.reason,
        )
    except UniverseRemoveConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "ticker_in_use",
                "conflicting_strategies": exc.strategies,
            },
        ) from exc
    except ValueError as exc:
        if "ticker_not_in_universe" in str(exc):
            raise HTTPException(status_code=404, detail="ticker_not_in_universe") from exc
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    await session.commit()

    return RemoveTickerResponse(
        ticker_removed=change.history_entry.ticker,
        history_entry=UniverseHistoryEntry(
            id=change.history_entry.id,
            market_code=change.history_entry.market_code,
            ticker=change.history_entry.ticker,
            action="remove",
            changed_at=change.history_entry.changed_at,
            changed_by=change.history_entry.changed_by,
            reason=change.history_entry.reason,
        ),
    )


@router.get(
    "/universe/{market_code}/history",
    response_model=UniverseHistoryResponse,
)
async def universe_history(
    market_code: str,
    session: SessionDep,
    limit: int = 50,
) -> UniverseHistoryResponse:
    if limit < 1:
        raise HTTPException(status_code=400, detail="limit must be >= 1")
    effective_limit = min(limit, 200)
    stmt = (
        select(_UniverseHistoryRow)
        .where(_UniverseHistoryRow.market_code == market_code)
        .order_by(_UniverseHistoryRow.id.desc())
        .limit(effective_limit)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    return UniverseHistoryResponse(
        entries=[
            UniverseHistoryEntry(
                id=r.id,
                market_code=r.market_code,
                ticker=r.ticker,
                action=r.action,
                changed_at=r.changed_at,
                changed_by=r.changed_by,
                reason=r.reason,
            )
            for r in rows
        ]
    )


@router.get("/markets", response_model=list[MarketRow])
async def markets(session: SessionDep, probe: bool = False) -> list[MarketRow]:
    """List markets. `?probe=true` runs a best-effort broker reachability check
    per distinct broker binding and surfaces the result on each row."""
    stmt = select(_MarketRow).order_by(_MarketRow.code)
    rows = list((await session.execute(stmt)).scalars().all())
    last_stmt = select(
        _BarRow.market_code,
        func.max(_BarRow.asof).label("last_asof"),
    ).group_by(_BarRow.market_code)
    last_by_market = {
        row.market_code: row.last_asof for row in (await session.execute(last_stmt)).all()
    }
    reachability: dict[str, tuple[bool, str]] = {}
    if probe:
        bindings = {r.broker_binding for r in rows}
        for binding in bindings:
            reachability[binding] = await _probe_broker(binding)
    reporting = get_settings().reporting_currency
    out: list[MarketRow] = []
    for r in rows:
        fx = await get_fx_rate(session=session, base=r.currency, quote=reporting)
        out.append(
            MarketRow(
                code=r.code,
                currency=r.currency,
                calendar=r.calendar,
                timezone=r.timezone,
                broker_binding=r.broker_binding,
                last_ingest_at=last_by_market.get(r.code),
                last_seen_at=r.created_at,
                broker_reachable=(
                    reachability[r.broker_binding][0] if r.broker_binding in reachability else None
                ),
                broker_status=(
                    reachability[r.broker_binding][1] if r.broker_binding in reachability else None
                ),
                fx_rate_to_reporting=fx,
            )
        )
    return out


def _brief(exc: BaseException, *, max_len: int = 120) -> str:
    """Single-line truncated error string for surfacing in the UI.

    Broker responses (e.g., Alpaca 401) can include an HTML error page in the
    exception message. Collapse all whitespace, drop tag soup, and cap length
    so the Markets table doesn't render a wall of nginx HTML in one cell.
    """
    import re as _re

    text = str(exc)
    text = _re.sub(r"<[^>]+>", " ", text)  # strip HTML tags
    text = _re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


async def _probe_broker(binding: str) -> tuple[bool, str]:
    """Best-effort reachability probe. Returns (reachable, message)."""
    from tradingtool.clients.brokers.alpaca import AlpacaBroker

    if binding != "alpaca":
        return False, f"no probe configured for {binding!r}"
    s = get_settings()
    broker = AlpacaBroker(mode="paper", settings=s)
    try:
        is_open = await broker.is_market_open()
        return True, f"market_open={is_open}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {_brief(exc)}"
    finally:
        await broker.close()


async def _settings_view(session: AsyncSession) -> list[SettingValue]:
    s = get_settings()
    live = await runtime_settings.get_live_trading_enabled(session)
    kill = await runtime_settings.get_live_kill_engaged(session)
    cap = await runtime_settings.get_max_live_strategies(session)
    live_source = await runtime_settings.get_effective_source(session, "live_trading_enabled")
    kill_source = await runtime_settings.get_effective_source(session, "live_kill_engaged")
    cap_source = await runtime_settings.get_effective_source(session, "system_max_live_strategies")
    live_by, live_at = await runtime_settings.get_row_metadata(session, "live_trading_enabled")
    kill_by, kill_at = await runtime_settings.get_row_metadata(session, "live_kill_engaged")
    cap_by, cap_at = await runtime_settings.get_row_metadata(session, "system_max_live_strategies")
    items: list[SettingValue] = [
        SettingValue(
            key="live_trading_enabled",
            value=str(live).lower(),
            writable=True,
            effective_source=live_source,
            updated_by=live_by,
            updated_at=live_at,
        ),
        SettingValue(
            key="live_kill_engaged",
            value=str(kill).lower(),
            writable=True,
            effective_source=kill_source,
            updated_by=kill_by,
            updated_at=kill_at,
        ),
        SettingValue(
            key="system_max_live_strategies",
            value=str(cap),
            writable=True,
            effective_source=cap_source,
            updated_by=cap_by,
            updated_at=cap_at,
        ),
        SettingValue(key="system_max_live_drawdown", value=str(s.system_max_live_drawdown)),
        SettingValue(key="reporting_currency", value=s.reporting_currency),
        SettingValue(key="frontend_origin", value=s.frontend_origin),
        SettingValue(key="alpaca_base_url_paper", value=s.alpaca_base_url_paper),
        SettingValue(key="alpaca_base_url_live", value=s.alpaca_base_url_live),
        SettingValue(key="alpaca_data_base_url", value=s.alpaca_data_base_url),
        SettingValue(
            key="alpaca_max_concurrent_requests", value=str(s.alpaca_max_concurrent_requests)
        ),
        SettingValue(key="alpaca_max_retries", value=str(s.alpaca_max_retries)),
        SettingValue(
            key="alpaca_api_key",
            value="••• set" if s.alpaca_api_key else "(unset)",
            sensitive=True,
        ),
        SettingValue(
            key="alpaca_api_secret",
            value="••• set" if s.alpaca_api_secret else "(unset)",
            sensitive=True,
        ),
    ]
    return items


@router.get("/settings", response_model=SettingsResponse)
async def settings_view(session: SessionDep) -> SettingsResponse:
    return SettingsResponse(values=await _settings_view(session))


@router.post("/settings/{key}", response_model=UpdateSettingResponse)
async def update_setting(
    key: str, body: UpdateSettingRequest, session: SessionDep
) -> UpdateSettingResponse:
    if key not in runtime_settings.WRITABLE_KEYS:
        raise HTTPException(status_code=400, detail="not_writable")

    value = body.value
    try:
        change = await runtime_settings.set_setting(
            session,
            key=key,
            value=value,
            changed_by=body.changed_by,
            reason=body.reason,
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Warning for cap-down below current live count.
    warning: str | None = None
    if key == runtime_settings.MAX_LIVE_STRATEGIES_KEY:
        new_cap = int(change.setting.value["max"])
        live_count = (
            await session.execute(
                select(func.count()).select_from(_StrategyRow).where(_StrategyRow.mode == "live")
            )
        ).scalar_one()
        if live_count > new_cap:
            warning = (
                f"Lowered cap to {new_cap}; you currently have "
                f"{live_count} live strategies. No new live promotions "
                f"allowed until at least {live_count - new_cap} demotions."
            )

    # Re-read effective_source + metadata (flush already happened inside set_setting).
    source = await runtime_settings.get_effective_source(session, key)
    updated_by, updated_at = await runtime_settings.get_row_metadata(session, key)
    setting_payload = SettingValue(
        key=key,
        value=str(value).lower() if isinstance(value, bool) else str(value),
        sensitive=False,
        writable=True,
        effective_source=source,
        updated_by=updated_by,
        updated_at=updated_at,
    )
    history_payload = SettingHistoryEntry(
        id=change.history_entry.id,
        key=change.history_entry.key,
        old_value=change.history_entry.old_value,
        new_value=change.history_entry.new_value,
        changed_at=change.history_entry.changed_at,
        changed_by=change.history_entry.changed_by,
        reason=change.history_entry.reason,
    )
    return UpdateSettingResponse(
        setting=setting_payload,
        history_entry=history_payload,
        warning=warning,
    )


@router.get("/settings/history", response_model=SettingsHistoryResponse)
async def settings_history(
    session: SessionDep,
    key: str | None = None,
    limit: int = _HISTORY_DEFAULT_LIMIT,
) -> SettingsHistoryResponse:
    effective_limit = max(1, min(limit, _HISTORY_MAX_LIMIT))
    stmt = select(_HistoryRow).order_by(_HistoryRow.id.desc()).limit(effective_limit)
    if key is not None:
        stmt = stmt.where(_HistoryRow.key == key)
    rows = list((await session.execute(stmt)).scalars().all())
    return SettingsHistoryResponse(
        entries=[
            SettingHistoryEntry(
                id=r.id,
                key=r.key,
                old_value=r.old_value,
                new_value=r.new_value,
                changed_at=r.changed_at,
                changed_by=r.changed_by,
                reason=r.reason,
            )
            for r in rows
        ]
    )
