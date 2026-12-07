import { render, screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import { MetricsTiles } from "../MetricsTiles";
import type { DashboardTotals } from "../../../types/dashboard";

const TOTALS: DashboardTotals = {
  total_equity: "24123",
  total_equity_live: "16000",
  total_equity_paper: "8123",
  total_cash: "8431",
  total_cash_live: "5210",
  total_cash_paper: "3221",
  pnl_today_live: "123",
  pnl_30d: "456",
  max_drawdown_30d: -0.021,
};

describe("MetricsTiles", () => {
  test("renders all five tile labels", () => {
    render(<MetricsTiles totals={TOTALS} />);
    expect(screen.getByText("Total equity")).toBeInTheDocument();
    expect(screen.getByText("Total cash")).toBeInTheDocument();
    expect(screen.getByText("Today's P&L (live)")).toBeInTheDocument();
    expect(screen.getByText("30-day P&L")).toBeInTheDocument();
    expect(screen.getByText("Max drawdown (30d)")).toBeInTheDocument();
  });

  test("Total cash value renders the formatted total", () => {
    render(<MetricsTiles totals={TOTALS} />);
    // formatMoney("8431") with maxFractionDigits=0, default currency EUR → "€8,431"
    expect(screen.getByText(/€8,431/)).toBeInTheDocument();
  });

  test("Total cash hint shows live · paper split", () => {
    render(<MetricsTiles totals={TOTALS} />);
    // Live €5,210 · Paper €3,221 (NBSP separator from the source string)
    const hint = screen.getByText(/Live\s+€5,210\s+·\s+Paper\s+€3,221/);
    expect(hint).toBeInTheDocument();
  });

  test("renders native USD currency and selected window labels", () => {
    render(<MetricsTiles totals={TOTALS} currency="USD" windowDays={7} />);
    expect(screen.getByText("$24,123")).toBeInTheDocument();
    expect(screen.getByText("7-day P&L")).toBeInTheDocument();
    expect(screen.getByText("Max drawdown (7d)")).toBeInTheDocument();
  });
});
