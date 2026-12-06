import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { StrategiesTable } from "../StrategiesTable";
import type { StrategyListItem } from "../../../types/strategies";

function row(over: Partial<StrategyListItem> = {}): StrategyListItem {
  return {
    name: "alpha",
    mode: "live",
    status: "enabled",
    markets: ["US"],
    capital_allocated: "10000",
    capital_currency: "EUR",
    equity: "10500",
    pnl_today: "100",
    pnl_all_time: "500",
    sharpe: 1.42,
    max_drawdown: -0.05,
    last_signal_at: "2026-05-15T12:00:00Z",
    ...over,
  };
}

function wrap(children: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return (
    <QueryClientProvider client={client}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("StrategiesTable", () => {
  it("renders one row per strategy with a name link", () => {
    render(
      wrap(
        <StrategiesTable
          strategies={[
            row(),
            row({ name: "beta", mode: "paper", status: "halted" }),
          ]}
        />,
      ),
    );
    const nameLinks = screen
      .getAllByRole("link")
      .filter((l) => l.getAttribute("href")?.startsWith("/strategies/"));
    expect(nameLinks.map((l) => l.getAttribute("href"))).toEqual([
      "/strategies/alpha",
      "/strategies/beta",
    ]);
    expect(screen.getByText("halted")).toBeInTheDocument();
  });

  it("shows empty state when filtered to nothing", () => {
    render(wrap(<StrategiesTable strategies={[]} />));
    expect(screen.getByText(/no strategies match/i)).toBeInTheDocument();
  });
});
