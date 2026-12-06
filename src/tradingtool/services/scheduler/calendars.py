"""Calendar arithmetic — thin wrapper over pandas-market-calendars.

Why a wrapper: the rest of the codebase should depend on a small surface
(four functions) rather than the full pandas-market-calendars API.
Keeps the dep swappable and tests focused.
"""

from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache

import pandas as pd
import pandas_market_calendars as mcal


@lru_cache(maxsize=8)
def _get_calendar(name: str) -> mcal.MarketCalendar:
    return mcal.get_calendar(name)


def trading_days(calendar_name: str, start: date, end: date) -> list[date]:
    """Inclusive list of trading dates in [start, end] for the given calendar."""
    cal = _get_calendar(calendar_name)
    schedule = cal.schedule(start_date=start, end_date=end)
    if schedule.empty:
        return []
    return [pd.Timestamp(ts).date() for ts in schedule.index]


def is_trading_day(calendar_name: str, asof: date) -> bool:
    return len(trading_days(calendar_name, asof, asof)) == 1


def next_close_time(calendar_name: str, asof: date) -> datetime:
    """Close datetime for the asof session (or the next trading session if
    asof is a non-trading day). Always timezone-aware."""
    cal = _get_calendar(calendar_name)
    end = asof + pd.Timedelta(days=14).to_pytimedelta()
    schedule = cal.schedule(start_date=asof, end_date=end)
    if schedule.empty:
        raise ValueError(f"no trading sessions for {calendar_name} between {asof} and {end}")
    close_ts = schedule["market_close"].iloc[0]
    result: datetime = pd.Timestamp(close_ts).to_pydatetime()
    return result


def next_open_time(calendar_name: str, asof: date) -> datetime:
    """Open datetime for the asof session (or next trading session)."""
    cal = _get_calendar(calendar_name)
    end = asof + pd.Timedelta(days=14).to_pytimedelta()
    schedule = cal.schedule(start_date=asof, end_date=end)
    if schedule.empty:
        raise ValueError(f"no trading sessions for {calendar_name} between {asof} and {end}")
    open_ts = schedule["market_open"].iloc[0]
    result: datetime = pd.Timestamp(open_ts).to_pydatetime()
    return result
