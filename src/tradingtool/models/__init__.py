"""SQLAlchemy models. Importing this package registers all models on Base.metadata."""

from tradingtool.models.backtest_run import BacktestRun
from tradingtool.models.base import Base
from tradingtool.models.daily_snapshot import DailySnapshot
from tradingtool.models.fill import Fill
from tradingtool.models.fx_rate import FxRateDaily
from tradingtool.models.market import Market
from tradingtool.models.market_data import MarketDataDaily
from tradingtool.models.market_universe import MarketUniverse, MarketUniverseHistory
from tradingtool.models.news_event import NewsEvent
from tradingtool.models.order import Order
from tradingtool.models.position import Position
from tradingtool.models.signal import Signal
from tradingtool.models.strategy import Strategy
from tradingtool.models.strategy_promotion_log import StrategyPromotionLog
from tradingtool.models.system_settings import SystemSetting, SystemSettingHistory
from tradingtool.models.ticker_quarantine import TickerQuarantine

__all__ = [
    "BacktestRun",
    "Base",
    "DailySnapshot",
    "Fill",
    "FxRateDaily",
    "Market",
    "MarketDataDaily",
    "MarketUniverse",
    "MarketUniverseHistory",
    "NewsEvent",
    "Order",
    "Position",
    "Signal",
    "Strategy",
    "StrategyPromotionLog",
    "SystemSetting",
    "SystemSettingHistory",
    "TickerQuarantine",
]
