"""signals_to_orders quarantine-gate unit tests.

Pure tests — no DB. Pass `quarantined_tickers` directly. Confirm the
gate drops only buys (side == 'buy') and leaves sells / zero-delta
no-ops alone.
"""

from __future__ import annotations

from decimal import Decimal

from tradingtool.schemas import Exit, Signal, TargetWeight
from tradingtool.services.execution_engine import signals_to_orders
from tradingtool.strategies.base import RiskConfig


def _baseline_kwargs(**overrides):
    base = {
        "current_positions": {"TLT": Decimal("10")},
        "equity": Decimal("10000"),
        "cash": Decimal("5000"),
        "sizing_prices": {"TLT": Decimal("100"), "SPY": Decimal("200")},
        "risk_config": RiskConfig(
            max_position_pct=1.0,
            max_gross_exposure=1.0,
            max_daily_loss_pct=0.5,
        ),
        "strategy_name": "s_one",
        "market_code": "US",
        "mode": "paper",
    }
    base.update(overrides)
    return base


def test_quarantine_drops_buy_on_quarantined_ticker():
    signals: list[Signal] = [TargetWeight(ticker="SPY", weight=0.5)]
    orders = signals_to_orders(
        signals=signals,
        quarantined_tickers={"SPY"},
        **_baseline_kwargs(current_positions={}),
    )
    assert orders == []


def test_quarantine_allows_buy_on_clean_ticker():
    signals: list[Signal] = [TargetWeight(ticker="SPY", weight=0.5)]
    orders = signals_to_orders(
        signals=signals,
        quarantined_tickers={"TLT"},
        **_baseline_kwargs(current_positions={}),
    )
    assert len(orders) == 1
    assert orders[0].ticker == "SPY"
    assert orders[0].side == "buy"


def test_quarantine_allows_sell_on_quarantined_ticker():
    signals: list[Signal] = [TargetWeight(ticker="TLT", weight=0.0)]
    orders = signals_to_orders(
        signals=signals,
        quarantined_tickers={"TLT"},
        **_baseline_kwargs(),
    )
    sells = [o for o in orders if o.side == "sell"]
    assert len(sells) == 1
    assert sells[0].ticker == "TLT"
    assert sells[0].qty == Decimal("10")


def test_quarantine_allows_exit_on_quarantined_ticker():
    signals: list[Signal] = [Exit(ticker="TLT")]
    orders = signals_to_orders(
        signals=signals,
        quarantined_tickers={"TLT"},
        **_baseline_kwargs(),
    )
    sells = [o for o in orders if o.side == "sell"]
    assert len(sells) == 1
    assert sells[0].ticker == "TLT"


def test_quarantine_empty_set_is_noop():
    signals: list[Signal] = [TargetWeight(ticker="SPY", weight=0.5)]
    orders = signals_to_orders(
        signals=signals,
        quarantined_tickers=set(),
        **_baseline_kwargs(current_positions={}),
    )
    assert len(orders) == 1
    assert orders[0].side == "buy"


def test_quarantine_mixed_basket():
    """SPY quarantined buy → drop; TLT clean → buy 30."""
    signals: list[Signal] = [
        TargetWeight(ticker="SPY", weight=0.3),
        TargetWeight(ticker="TLT", weight=0.4),
    ]
    orders = signals_to_orders(
        signals=signals,
        quarantined_tickers={"SPY"},
        **_baseline_kwargs(
            current_positions={"TLT": Decimal("10")},
            sizing_prices={"SPY": Decimal("200"), "TLT": Decimal("100")},
        ),
    )
    tickers_by_side = {(o.ticker, o.side) for o in orders}
    assert tickers_by_side == {("TLT", "buy")}
