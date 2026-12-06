"""Pydantic value objects + API I/O schemas."""

from tradingtool.schemas.backtests import (
    BacktestRunDetail,
    BacktestRunSummary,
    RunBacktestRequest,
)
from tradingtool.schemas.dashboard import (
    DashboardAlert,
    DashboardEquityPoint,
    DashboardSummary,
    DashboardTotals,
    StrategyCard,
)
from tradingtool.schemas.fill import Fill
from tradingtool.schemas.market import Market
from tradingtool.schemas.order import Order, OrderSide, OrderStatus, OrderType
from tradingtool.schemas.position import Position
from tradingtool.schemas.promotion import (
    PromoteRequest,
    PromotionCandidate,
    PromotionLogEntry,
)
from tradingtool.schemas.signal import Exit, Signal, TargetShares, TargetWeight
from tradingtool.schemas.strategies import (
    HaltStrategyRequest,
    StrategyActivityItem,
    StrategyCriteriaResponse,
    StrategyCriterionResult,
    StrategyDetail,
    StrategyEquityOverlay,
    StrategyEquityRow,
    StrategyListItem,
    StrategyPositionRow,
    UnhaltStrategyRequest,
)

__all__ = [
    "BacktestRunDetail",
    "BacktestRunSummary",
    "DashboardAlert",
    "DashboardEquityPoint",
    "DashboardSummary",
    "DashboardTotals",
    "Exit",
    "Fill",
    "HaltStrategyRequest",
    "Market",
    "Order",
    "OrderSide",
    "OrderStatus",
    "OrderType",
    "Position",
    "PromoteRequest",
    "PromotionCandidate",
    "PromotionLogEntry",
    "RunBacktestRequest",
    "Signal",
    "StrategyActivityItem",
    "StrategyCard",
    "StrategyCriteriaResponse",
    "StrategyCriterionResult",
    "StrategyDetail",
    "StrategyEquityOverlay",
    "StrategyEquityRow",
    "StrategyListItem",
    "StrategyPositionRow",
    "TargetShares",
    "TargetWeight",
    "UnhaltStrategyRequest",
]
