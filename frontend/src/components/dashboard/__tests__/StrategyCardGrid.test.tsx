import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { StrategyCardGrid } from "../StrategyCardGrid";
import type { StrategyCard } from "../../../types/dashboard";

function makeCard(overrides: Partial<StrategyCard> = {}): StrategyCard {
  return {
    name: "alpha",
    mode: "live",
    status: "enabled",
    market: "US",
    capital_allocated: "10000",
    capital_currency: "EUR",
    cash: null,
    equity: "10500",
    pnl_today: "100",
    pnl_30d: "500",
    drawdown: -0.02,
    sparkline: [10000, 10250, 10500],
    ...overrides,
  };
}

describe("StrategyCardGrid", () => {
  it("renders one card per strategy with a link to detail page", () => {
    render(
      <MemoryRouter>
        <StrategyCardGrid
          strategies={[
            makeCard({ capital_currency: "USD", cash: "4213.00" }),
            makeCard({ name: "beta", mode: "paper", status: "halted" }),
          ]}
        />
      </MemoryRouter>,
    );
    const links = screen.getAllByRole("link");
    expect(links.map((l) => l.getAttribute("href"))).toEqual([
      "/strategies/alpha",
      "/strategies/beta",
    ]);
    expect(screen.getByText("halted")).toBeInTheDocument();
    // Cash row renders.
    expect(screen.getAllByText("Cash").length).toBeGreaterThanOrEqual(1);
    // Card 1 (USD, cash=4213.00): formatMoney with maxFractionDigits=0 → "$4,213"
    expect(screen.getByText(/\$4,213/)).toBeInTheDocument();
    // Card 2 (EUR, cash=null): formatMoney(null, "EUR") → "EUR —" (NBSP between EUR and —)
    // The em-dash placeholder should appear at least once for the null row.
    expect(screen.getAllByText(/—/).length).toBeGreaterThanOrEqual(1);
  });

  it("shows empty state when no strategies", () => {
    render(
      <MemoryRouter>
        <StrategyCardGrid strategies={[]} />
      </MemoryRouter>,
    );
    expect(screen.getByText(/no strategies registered/i)).toBeInTheDocument();
  });
});
