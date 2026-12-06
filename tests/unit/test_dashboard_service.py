"""dashboard_service — pure aggregator helpers."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from tradingtool.schemas.dashboard import DashboardEquityPoint
from tradingtool.services.dashboard_service import (
    build_strategy_cards,
    compute_totals,
    max_drawdown_from_curve,
)


def _pt(
    d: str,
    live: str,
    paper: str,
    cash_live: str = "0",
    cash_paper: str = "0",
) -> DashboardEquityPoint:
    return DashboardEquityPoint(
        asof=date.fromisoformat(d),
        equity_live=Decimal(live),
        equity_paper=Decimal(paper),
        cash_live=Decimal(cash_live),
        cash_paper=Decimal(cash_paper),
    )


class TestComputeTotals:
    def test_sums_modes_and_pnl_windows(self) -> None:
        curve = [
            _pt("2026-04-15", "10000", "5000"),
            _pt("2026-05-14", "10500", "5300"),
            _pt("2026-05-15", "10600", "5400"),
        ]
        totals = compute_totals(equity_curve=curve, asof=date(2026, 5, 15))
        assert totals.total_equity == Decimal("16000")
        assert totals.total_equity_live == Decimal("10600")
        assert totals.total_equity_paper == Decimal("5400")
        assert totals.pnl_today_live == Decimal("100")
        assert totals.pnl_30d == Decimal("1000")
        assert totals.max_drawdown_30d == 0.0

    def test_empty_curve_yields_zero_totals(self) -> None:
        totals = compute_totals(equity_curve=[], asof=date(2026, 5, 15))
        assert totals.total_equity == Decimal("0")
        assert totals.pnl_today_live == Decimal("0")
        assert totals.max_drawdown_30d == 0.0

    def test_cash_totals_from_latest_curve_point(self) -> None:
        curve = [
            _pt(
                "2026-04-15",
                "10000",
                "5000",
                cash_live="3000",
                cash_paper="2000",
            ),
            _pt(
                "2026-05-15",
                "10600",
                "5400",
                cash_live="3200",
                cash_paper="2100",
            ),
        ]
        totals = compute_totals(equity_curve=curve, asof=date(2026, 5, 15))
        assert totals.total_cash_live == Decimal("3200")
        assert totals.total_cash_paper == Decimal("2100")
        assert totals.total_cash == Decimal("5300")

    def test_cash_totals_zero_on_empty_curve(self) -> None:
        totals = compute_totals(equity_curve=[], asof=date(2026, 5, 15))
        assert totals.total_cash == Decimal("0")
        assert totals.total_cash_live == Decimal("0")
        assert totals.total_cash_paper == Decimal("0")


class TestMaxDrawdownFromCurve:
    def test_detects_30pct_dd(self) -> None:
        curve = [
            _pt("2026-05-13", "10000", "0"),
            _pt("2026-05-14", "8000", "0"),
            _pt("2026-05-15", "7000", "0"),
        ]
        result = max_drawdown_from_curve(curve)
        assert result == pytest.approx(-0.3, abs=1e-9)

    def test_zero_on_monotonic_curve(self) -> None:
        curve = [_pt("2026-05-13", "1000", "0"), _pt("2026-05-14", "1100", "0")]
        assert max_drawdown_from_curve(curve) == 0.0


class _FakeStrategy:
    def __init__(self, name: str, mode: str = "paper", status: str = "enabled") -> None:
        self.name = name
        self.mode = mode
        self.status = status
        self.markets = ["US"]
        self.capital_allocated = Decimal("10000")
        self.capital_currency = "EUR"
        self.cash_balance = Decimal("10000")


class _FakeSnap:
    def __init__(
        self,
        name: str,
        mode: str,
        asof_iso: str,
        equity: str,
        pnl_day: str,
        dd: str,
        cash: str = "0",
    ) -> None:
        self.strategy_name = name
        self.mode = mode
        self.asof = date.fromisoformat(asof_iso)
        self.equity = Decimal(equity)
        self.cash = Decimal(cash)
        self.pnl_day = Decimal(pnl_day)
        self.drawdown = Decimal(dd)


class TestBuildStrategyCards:
    def test_includes_one_card_per_strategy_with_latest_snapshot(self) -> None:
        strategies = [
            _FakeStrategy("alpha", mode="live"),
            _FakeStrategy("beta", mode="paper"),
        ]
        snapshots = [
            _FakeSnap("alpha", "live", "2026-04-15", "10000", "0", "0"),
            _FakeSnap("alpha", "live", "2026-05-15", "10500", "75", "-0.02"),
            _FakeSnap("beta", "paper", "2026-04-15", "5000", "0", "0"),
            _FakeSnap("beta", "paper", "2026-05-15", "5200", "10", "-0.01"),
        ]
        cards = build_strategy_cards(
            strategies=strategies,
            snapshots=snapshots,
            asof=date(2026, 5, 15),
        )
        assert {c.name for c in cards} == {"alpha", "beta"}
        alpha = next(c for c in cards if c.name == "alpha")
        assert alpha.mode == "live"
        assert alpha.equity == Decimal("10500")
        assert alpha.pnl_today == Decimal("75")
        assert alpha.pnl_30d == Decimal("500")
        assert alpha.drawdown == pytest.approx(-0.02)

    def test_strategy_without_snapshots_returns_none_metrics(self) -> None:
        cards = build_strategy_cards(
            strategies=[_FakeStrategy("orphan")],
            snapshots=[],
            asof=date(2026, 5, 15),
        )
        assert cards[0].equity is None
        assert cards[0].pnl_today is None
        assert cards[0].pnl_30d is None
        assert cards[0].drawdown is None

    def test_card_cash_from_latest_snapshot(self) -> None:
        strategies = [_FakeStrategy("alpha", mode="paper")]
        snapshots = [
            _FakeSnap(
                "alpha",
                "paper",
                "2026-04-15",
                "5000",
                "0",
                "0",
                cash="5000",
            ),
            _FakeSnap(
                "alpha",
                "paper",
                "2026-05-15",
                "5200",
                "10",
                "-0.01",
                cash="4150",
            ),
        ]
        cards = build_strategy_cards(
            strategies=strategies,
            snapshots=snapshots,
            asof=date(2026, 5, 15),
        )
        assert cards[0].cash == Decimal("4150")

    def test_card_cash_falls_back_to_live_balance_without_snapshot(self) -> None:
        """Until the first EOD snapshot runs, the strategy card has no snapshot
        row to read cash from. Falling back to `strategies.cash_balance` gives
        the operator a useful number from day one — otherwise the card sits
        at "—" for the whole first paper-trading day even though a tick may
        already have moved cash."""
        strategy = _FakeStrategy("orphan", mode="paper")
        strategy.cash_balance = Decimal("2200")
        cards = build_strategy_cards(
            strategies=[strategy],
            snapshots=[],
            asof=date(2026, 5, 15),
        )
        assert cards[0].cash == Decimal("2200")
        # Other metrics still need a snapshot — equity/P&L can't be computed
        # without one. Only cash has a live fallback because the strategies
        # row stores it directly.
        assert cards[0].equity is None
        assert cards[0].pnl_today is None
        assert cards[0].drawdown is None
