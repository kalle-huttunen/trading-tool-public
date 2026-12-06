"""Risk caps — pure functions on proposed orders.

Per-strategy caps applied at order-generation time:
  - max_position_pct: single-ticker exposure cap
  - max_gross_exposure: total invested / equity cap
  - implicit cash check: a buy can't cost more than available cash

Deferred:
  - max_sector_pct: requires sector metadata not in v1 schema
  - max_daily_loss_pct: not a per-order check; halt trigger in EOD snapshot

Convention: orders are evaluated in submission order; gross-exposure
state is updated as accepted orders accumulate. So if order N gets
rejected on gross-exposure, orders N+1, N+2... see the pre-N gross
total (no double-counting the rejected one).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from tradingtool.services.execution_engine import ProposedOrder, RejectionReason
from tradingtool.strategies.base import RiskConfig

logger = logging.getLogger(__name__)


class RiskCheckResult(BaseModel):
    """Per-order outcome of risk checking."""

    model_config = ConfigDict(frozen=True)

    proposed: ProposedOrder
    accepted: bool
    rejection: RejectionReason | None = None


def apply_risk_caps(
    *,
    proposed_orders: Sequence[ProposedOrder],
    current_positions: dict[str, Decimal],
    equity: Decimal,
    cash: Decimal,
    sizing_prices: dict[str, Decimal],
    risk_config: RiskConfig,
) -> list[RiskCheckResult]:
    """Apply per-strategy risk caps to a list of proposed orders.

    Args:
        cash: Real cash balance read from the ledger (cash_ledger_service).
              Caller is responsible for fetching this before invoking the
              risk pipeline. May be negative if fees/fills overshot the
              estimated pre-trade reservation; we pass that through rather
              than silently clamping — negative cash naturally refuses all
              buys (since notional > cash_remaining is always true) while
              sells still work, and the daily reconcile_cash job will
              surface any drift > $0.01.

    Returns one RiskCheckResult per non-zero-qty proposed order.
    """
    results: list[RiskCheckResult] = []
    gross_invested = _initial_gross(current_positions, sizing_prices)
    cash_remaining = cash

    for order in proposed_orders:
        if order.qty == 0:
            continue
        rejection = _check_order(
            order=order,
            current_positions=current_positions,
            equity=equity,
            sizing_prices=sizing_prices,
            risk_config=risk_config,
            gross_invested=gross_invested,
            cash_remaining=cash_remaining,
        )
        accepted = rejection is None
        results.append(RiskCheckResult(proposed=order, accepted=accepted, rejection=rejection))
        if accepted:
            price = sizing_prices[order.ticker]
            notional = order.qty * price
            if order.side == "buy":
                gross_invested += notional
                cash_remaining -= notional
            else:
                gross_invested = max(Decimal("0"), gross_invested - notional)
                cash_remaining += notional
    return results


def _initial_gross(positions: dict[str, Decimal], sizing_prices: dict[str, Decimal]) -> Decimal:
    total = Decimal("0")
    for ticker, qty in positions.items():
        price = sizing_prices.get(ticker, Decimal("0"))
        total += abs(qty * price)
    return total


def _check_order(
    *,
    order: ProposedOrder,
    current_positions: dict[str, Decimal],
    equity: Decimal,
    sizing_prices: dict[str, Decimal],
    risk_config: RiskConfig,
    gross_invested: Decimal,
    cash_remaining: Decimal,
) -> RejectionReason | None:
    if order.ticker not in sizing_prices:
        return RejectionReason.RISK_POSITION_CAP
    price = sizing_prices[order.ticker]
    notional = order.qty * price
    current_qty = current_positions.get(order.ticker, Decimal("0"))

    # Post-trade single-ticker exposure (absolute value).
    delta = order.qty if order.side == "buy" else -order.qty
    post_qty = current_qty + delta
    post_position_value = abs(post_qty * price)
    if equity > 0:
        post_position_pct = post_position_value / equity
        if post_position_pct > Decimal(str(risk_config.max_position_pct)):
            return RejectionReason.RISK_POSITION_CAP

    # Post-trade gross exposure (sum of absolutes).
    if order.side == "buy":
        new_gross = gross_invested + notional
    else:
        new_gross = max(Decimal("0"), gross_invested - notional)
    if equity > 0:
        post_gross_pct = new_gross / equity
        if post_gross_pct > Decimal(str(risk_config.max_gross_exposure)):
            return RejectionReason.RISK_GROSS_EXPOSURE_CAP

    # Cash sufficiency (buys only).
    if order.side == "buy" and notional > cash_remaining:
        return RejectionReason.RISK_CASH_INSUFFICIENT

    return None
