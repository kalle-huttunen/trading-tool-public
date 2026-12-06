"""strategies_service pure helpers."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace

from tradingtool.schemas.strategies import StrategyActivityItem
from tradingtool.services.strategies_service import (
    _max_dd_from_equity,
    _sharpe_from_pnl_series,
    merge_activity,
)


def _signal(
    asof_iso: str = "2026-05-15",
    signal_type: str = "target_weight",
    ticker: str = "SPY",
) -> SimpleNamespace:
    return SimpleNamespace(
        strategy_name="alpha",
        mode="paper",
        asof=date.fromisoformat(asof_iso),
        signal_type=signal_type,
        ticker=ticker,
        target=Decimal("0.5"),
        raw={"weight": 0.5},
        emitted_at=datetime(2026, 5, 15, 12, 0, tzinfo=UTC),
    )


def _order(side: str = "buy") -> SimpleNamespace:
    return SimpleNamespace(
        id=1,
        side=side,
        qty=Decimal("10"),
        ticker="SPY",
        status="filled",
        order_type="market",
        mode="paper",
        created_at=datetime(2026, 5, 15, 12, 5, tzinfo=UTC),
    )


def _fill() -> SimpleNamespace:
    return SimpleNamespace(
        order_id=1,
        qty=Decimal("10"),
        price=Decimal("450.50"),
        fee=Decimal("0.10"),
        currency="USD",
        filled_at=datetime(2026, 5, 15, 12, 10, tzinfo=UTC),
    )


class TestMergeActivity:
    def test_combines_three_kinds(self) -> None:
        items = merge_activity(
            signals=[_signal()],
            orders=[_order()],
            fills=[_fill()],
        )
        kinds = [it.kind for it in items]
        assert sorted(kinds) == ["fill", "order", "signal"]
        signal_item = next(it for it in items if it.kind == "signal")
        assert signal_item.summary == "target_weight SPY"
        assert isinstance(signal_item, StrategyActivityItem)

    def test_empty_inputs_yield_empty_output(self) -> None:
        assert merge_activity(signals=[], orders=[], fills=[]) == []


class TestSharpe:
    def test_returns_none_under_two_points(self) -> None:
        assert _sharpe_from_pnl_series([1.0]) is None

    def test_zero_variance_returns_none(self) -> None:
        assert _sharpe_from_pnl_series([0.5, 0.5, 0.5]) is None

    def test_zero_mean_returns_zero(self) -> None:
        sharpe = _sharpe_from_pnl_series([1.0, -1.0, 1.0, -1.0])
        assert sharpe is not None
        assert abs(sharpe) < 1e-6


class TestMaxDD:
    def test_detects_20pct_dd(self) -> None:
        result = _max_dd_from_equity([Decimal("100"), Decimal("80")])
        assert result is not None
        assert abs(result + 0.2) < 1e-9

    def test_none_under_two_points(self) -> None:
        assert _max_dd_from_equity([Decimal("100")]) is None
