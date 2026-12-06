"""Calendar helpers — thin wrapper over pandas-market-calendars.

Tests focus on the boundary behavior we care about: NYSE trading days,
holidays we know (US Independence Day, MLK Day), close times in EST/EDT,
and timezone correctness."""

from datetime import date
from zoneinfo import ZoneInfo

import pytest

from tradingtool.services.scheduler.calendars import (
    is_trading_day,
    next_close_time,
    next_open_time,
    trading_days,
)


def test_trading_days_excludes_weekends() -> None:
    days = trading_days("NYSE", date(2025, 6, 2), date(2025, 6, 6))  # Mon-Fri
    assert days == [
        date(2025, 6, 2),
        date(2025, 6, 3),
        date(2025, 6, 4),
        date(2025, 6, 5),
        date(2025, 6, 6),
    ]
    with_weekend = trading_days("NYSE", date(2025, 6, 2), date(2025, 6, 8))
    assert with_weekend == days


def test_trading_days_excludes_us_independence_day() -> None:
    """July 4, 2025 is Friday — NYSE closed."""
    days = trading_days("NYSE", date(2025, 7, 1), date(2025, 7, 7))
    assert date(2025, 7, 4) not in days
    assert date(2025, 7, 3) in days
    assert date(2025, 7, 7) in days


def test_is_trading_day_basic() -> None:
    assert is_trading_day("NYSE", date(2025, 6, 2)) is True
    assert is_trading_day("NYSE", date(2025, 6, 7)) is False
    assert is_trading_day("NYSE", date(2025, 7, 4)) is False


def test_next_close_time_on_trading_day() -> None:
    """NYSE closes at 16:00 America/New_York. In June 2025 (EDT), that's 20:00 UTC."""
    close = next_close_time("NYSE", date(2025, 6, 2))
    ny = close.astimezone(ZoneInfo("America/New_York"))
    assert ny.hour == 16
    assert ny.minute == 0
    assert ny.date() == date(2025, 6, 2)


def test_next_close_time_skips_holiday() -> None:
    close = next_close_time("NYSE", date(2025, 7, 4))
    assert close.astimezone(ZoneInfo("America/New_York")).date() == date(2025, 7, 7)


def test_next_open_time_on_trading_day() -> None:
    open_dt = next_open_time("NYSE", date(2025, 6, 2))
    ny = open_dt.astimezone(ZoneInfo("America/New_York"))
    assert ny.hour == 9
    assert ny.minute == 30
    assert ny.date() == date(2025, 6, 2)


def test_unknown_calendar_raises() -> None:
    with pytest.raises(Exception, match="UNKNOWN_CAL_XYZ|exchange"):
        trading_days("UNKNOWN_CAL_XYZ", date(2025, 1, 1), date(2025, 1, 5))
