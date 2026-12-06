"""Backtest engine — public surface."""

from tradingtool.services.backtest.data_source import (
    DBMarketDataSource,
    InMemoryMarketDataSource,
    MarketDataSource,
)
from tradingtool.services.backtest.engine import run_backtest
from tradingtool.services.backtest.persistence import save_backtest_result
from tradingtool.services.backtest.result import (
    BacktestResult,
    BacktestSummary,
    EquityPoint,
    Trade,
)

__all__ = [
    "BacktestResult",
    "BacktestSummary",
    "DBMarketDataSource",
    "EquityPoint",
    "InMemoryMarketDataSource",
    "MarketDataSource",
    "Trade",
    "run_backtest",
    "save_backtest_result",
]
