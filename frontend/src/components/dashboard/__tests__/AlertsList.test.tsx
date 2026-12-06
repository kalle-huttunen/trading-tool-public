import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AlertsList } from "../AlertsList";

describe("AlertsList", () => {
  it("renders 'no active alerts' when the list is empty", () => {
    render(<AlertsList alerts={[]} />);
    expect(screen.getByText(/no active alerts/i)).toBeInTheDocument();
  });

  it("renders one entry per alert", () => {
    render(
      <AlertsList
        alerts={[
          {
            kind: "strategy_halted",
            title: "Strategy halted: alpha",
            detail: "mode=live",
            strategy_name: "alpha",
            url: "",
          },
          {
            kind: "system_kill_engaged",
            title: "System live kill switch is engaged",
            detail: "set live_kill_engaged to clear",
            strategy_name: null,
            url: "",
          },
          {
            kind: "news_action",
            title: "News halt: dual_momentum_weekly",
            detail: "Breaking: SPY plunges on Fed news (SPY)",
            strategy_name: "dual_momentum_weekly",
            url: "https://example.com/news/dashboard-test-1",
          },
        ]}
      />,
    );
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(screen.getByText("Strategy halted: alpha")).toBeInTheDocument();
    expect(screen.getByText("News halt: dual_momentum_weekly")).toBeInTheDocument();

    const link = screen.getByRole("link", { name: /open article/i });
    expect(link).toHaveAttribute("href", "https://example.com/news/dashboard-test-1");
  });

  it("renders ticker_quarantined alerts", () => {
    render(
      <AlertsList
        alerts={[
          {
            kind: "ticker_quarantined",
            title: "s_one: 1 ticker quarantined",
            detail: "TLT (soonest expiry: 2026-05-19T12:00:00Z)",
            strategy_name: "s_one",
            url: "/strategies/s_one#quarantines",
          },
        ]}
      />,
    );
    expect(screen.getByText(/1 ticker quarantined/i)).toBeInTheDocument();
  });
});
