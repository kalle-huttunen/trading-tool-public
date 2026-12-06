"""apply_risk_caps — pure function on (proposed_orders, positions, equity, cash, risk_config).

Returns a list of RiskCheckResult objects (proposed_order, accepted, rejection).
Caller persists the accepted/rejected breakdown."""

from decimal import Decimal

from tradingtool.services.execution_engine import ProposedOrder, RejectionReason
from tradingtool.services.risk_service import apply_risk_caps
from tradingtool.strategies.base import RiskConfig


def _o(ticker: str, side: str, qty: str) -> ProposedOrder:
    return ProposedOrder(ticker=ticker, side=side, qty=Decimal(qty))  # type: ignore[arg-type]


def test_order_under_position_cap_is_accepted() -> None:
    """20% target with 25% cap → accepted."""
    risk = RiskConfig(max_position_pct=0.25, max_gross_exposure=1.0)
    proposed = [_o("SPY", "buy", "20")]
    sizing = {"SPY": Decimal("100")}  # 20 * 100 = $2000 = 20% of $10000
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices=sizing,
        risk_config=risk,
    )
    assert len(results) == 1
    assert results[0].accepted
    assert results[0].rejection is None


def test_order_breaching_position_cap_is_rejected() -> None:
    risk = RiskConfig(max_position_pct=0.25, max_gross_exposure=1.0)
    proposed = [_o("SPY", "buy", "30")]
    sizing = {"SPY": Decimal("100")}
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices=sizing,
        risk_config=risk,
    )
    assert not results[0].accepted
    assert results[0].rejection == RejectionReason.RISK_POSITION_CAP


def test_position_cap_considers_existing_position() -> None:
    risk = RiskConfig(max_position_pct=0.25, max_gross_exposure=1.0)
    proposed = [_o("SPY", "buy", "15")]
    sizing = {"SPY": Decimal("100")}
    positions = {"SPY": Decimal("15")}  # already 15% allocated
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions=positions,
        equity=Decimal("10000"),
        cash=Decimal("8500"),  # 10000 - 1500 existing SPY position
        sizing_prices=sizing,
        risk_config=risk,
    )
    assert not results[0].accepted
    assert results[0].rejection == RejectionReason.RISK_POSITION_CAP


def test_position_cap_uses_post_trade_qty_for_sells() -> None:
    """Selling reduces exposure; the cap shouldn't reject a sell that
    moves us further INTO compliance."""
    risk = RiskConfig(max_position_pct=0.10, max_gross_exposure=1.0)
    proposed = [_o("SPY", "sell", "20")]
    sizing = {"SPY": Decimal("100")}
    positions = {"SPY": Decimal("25")}  # currently 25% (over cap)
    # After sell: 5 shares = 5%, under cap → ACCEPT.
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions=positions,
        equity=Decimal("10000"),
        cash=Decimal("7500"),  # 10000 - 2500 existing SPY position
        sizing_prices=sizing,
        risk_config=risk,
    )
    assert results[0].accepted


def test_gross_exposure_cap_aggregates_across_tickers() -> None:
    risk = RiskConfig(max_position_pct=0.50, max_gross_exposure=0.80)
    proposed = [
        _o("SPY", "buy", "50"),
        _o("QQQ", "buy", "50"),
    ]
    sizing = {"SPY": Decimal("100"), "QQQ": Decimal("100")}
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices=sizing,
        risk_config=risk,
    )
    assert results[0].accepted
    assert not results[1].accepted
    assert results[1].rejection == RejectionReason.RISK_GROSS_EXPOSURE_CAP


def test_cash_insufficient_rejects_buy() -> None:
    """Buy a different ticker that's within position+gross caps but exceeds
    available cash (cash passed explicitly from the ledger)."""
    # SPY already 80 shares @ $100 = $8000 = 80% of equity → cash = $2000.
    positions = {"SPY": Decimal("80")}
    sizing = {"SPY": Decimal("100"), "QQQ": Decimal("100")}
    # Buy 30 QQQ at $100 = $3000. Position cap (30% of equity) and gross
    # cap (now 110% > 100% cap) both fail; cash also fails. Position cap
    # is checked first — adjust risk_config so position+gross both pass.
    risk = RiskConfig(max_position_pct=0.50, max_gross_exposure=2.0)
    proposed = [_o("QQQ", "buy", "30")]  # 30% of equity, within position cap
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions=positions,
        equity=Decimal("10000"),
        cash=Decimal("2000"),  # explicit: only $2000 cash remaining
        sizing_prices=sizing,
        risk_config=risk,
    )
    assert not results[0].accepted
    assert results[0].rejection == RejectionReason.RISK_CASH_INSUFFICIENT


def test_zero_qty_order_is_filtered() -> None:
    risk = RiskConfig()
    proposed = [_o("SPY", "buy", "0")]
    sizing = {"SPY": Decimal("100")}
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices=sizing,
        risk_config=risk,
    )
    assert results == []


def test_missing_sizing_price_rejects_with_position_cap_reason() -> None:
    """Fail closed: missing price → cap rejection, not crash."""
    risk = RiskConfig()
    proposed = [_o("SPY", "buy", "10")]
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions={},
        equity=Decimal("10000"),
        cash=Decimal("10000"),
        sizing_prices={},
        risk_config=risk,
    )
    assert not results[0].accepted
    assert results[0].rejection == RejectionReason.RISK_POSITION_CAP


def test_buy_refused_when_equity_high_but_cash_low() -> None:
    """Equity is 10k (mostly tied up in positions) but cash is only 100.
    A $500 buy should be refused on cash, not equity."""
    risk = RiskConfig(max_position_pct=0.50, max_gross_exposure=2.0)
    proposed = [_o("SPY", "buy", "5")]
    sizing = {"SPY": Decimal("100"), "QQQ": Decimal("330")}
    positions = {"QQQ": Decimal("30")}  # 30 * 330 = $9900 of equity tied up
    results = apply_risk_caps(
        proposed_orders=proposed,
        current_positions=positions,
        equity=Decimal("10000"),
        cash=Decimal("100"),  # only $100 cash despite $10k equity
        sizing_prices=sizing,
        risk_config=risk,
    )
    assert any(r.rejection == RejectionReason.RISK_CASH_INSUFFICIENT for r in results)
