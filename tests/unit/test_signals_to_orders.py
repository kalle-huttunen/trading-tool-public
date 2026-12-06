"""signals_to_orders — strategy intent → list[Order]."""

from decimal import Decimal

from tradingtool.schemas import Exit, TargetShares, TargetWeight
from tradingtool.services.execution_engine import (
    RejectionReason,
    signals_to_orders,
)
from tradingtool.strategies.base import RiskConfig


def test_target_weight_produces_buy_order_when_no_position() -> None:
    orders = signals_to_orders(
        signals=[TargetWeight(ticker="SPY", weight=0.5)],
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(max_position_pct=0.5),
        strategy_name="test",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert len(orders) == 1
    o = orders[0]
    assert o.ticker == "SPY"
    assert o.side == "buy"
    assert o.qty == Decimal("50")
    assert o.order_type == "market"
    assert o.status == "submitting"
    assert o.strategy_name == "test"
    assert o.market_code == "US"
    assert o.mode == "paper"


def test_target_weight_floor_rounds_down() -> None:
    orders = signals_to_orders(
        signals=[TargetWeight(ticker="SPY", weight=0.5)],
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices={"SPY": Decimal("330")},  # 10000*0.5 / 330 = 15.15 → 15
        risk_config=RiskConfig(max_position_pct=0.5),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert orders[0].qty == Decimal("15")


def test_target_weight_matching_existing_qty_emits_no_order() -> None:
    orders = signals_to_orders(
        signals=[TargetWeight(ticker="SPY", weight=0.5)],
        current_positions={"SPY": Decimal("50")},
        equity=Decimal("10000"),
        cash=Decimal("5000"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert orders == []


def test_target_weight_under_target_emits_buy() -> None:
    orders = signals_to_orders(
        signals=[TargetWeight(ticker="SPY", weight=0.5)],
        current_positions={"SPY": Decimal("30")},
        equity=Decimal("10000"),
        cash=Decimal("7000"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(max_position_pct=0.5),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert orders[0].side == "buy"
    assert orders[0].qty == Decimal("20")


def test_target_weight_over_target_emits_sell() -> None:
    orders = signals_to_orders(
        signals=[TargetWeight(ticker="SPY", weight=0.5)],
        current_positions={"SPY": Decimal("80")},
        equity=Decimal("10000"),
        cash=Decimal("2000"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(max_position_pct=1.0, max_gross_exposure=1.0),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert orders[0].side == "sell"
    assert orders[0].qty == Decimal("30")


def test_exit_signal_emits_sell_of_full_position() -> None:
    orders = signals_to_orders(
        signals=[Exit(ticker="SPY")],
        current_positions={"SPY": Decimal("100")},
        equity=Decimal("10000"),
        cash=Decimal("0"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(max_position_pct=1.0, max_gross_exposure=1.0),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert orders[0].side == "sell"
    assert orders[0].qty == Decimal("100")


def test_target_shares_signal_emits_exact_delta() -> None:
    orders = signals_to_orders(
        signals=[TargetShares(ticker="SPY", qty=25)],
        current_positions={"SPY": Decimal("10")},
        equity=Decimal("10000"),
        cash=Decimal("9000"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(max_position_pct=0.5),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert orders[0].side == "buy"
    assert orders[0].qty == Decimal("15")


def test_duplicate_signals_for_same_ticker_last_wins() -> None:
    orders = signals_to_orders(
        signals=[
            TargetWeight(ticker="SPY", weight=0.5),
            TargetWeight(ticker="SPY", weight=0.0),
        ],
        current_positions={"SPY": Decimal("20")},
        equity=Decimal("10000"),
        cash=Decimal("8000"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(max_position_pct=1.0, max_gross_exposure=1.0),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert orders[0].side == "sell"
    assert orders[0].qty == Decimal("20")


def test_risk_cap_breach_marks_order_rejected() -> None:
    orders = signals_to_orders(
        signals=[TargetWeight(ticker="SPY", weight=0.9)],
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(max_position_pct=0.25),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert len(orders) == 1
    assert orders[0].status == "rejected"
    assert orders[0].rejection_reason == RejectionReason.RISK_POSITION_CAP.value


def test_missing_sizing_price_skips_signal() -> None:
    orders = signals_to_orders(
        signals=[TargetWeight(ticker="DELISTED", weight=0.5)],
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices={"SPY": Decimal("100")},
        risk_config=RiskConfig(),
        strategy_name="t",
        market_code="US",
        mode="paper",
        quarantined_tickers=set(),
    )
    assert orders == []
