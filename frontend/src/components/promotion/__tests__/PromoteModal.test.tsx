import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PromoteModal } from "../PromoteModal";
import type { PromotionCandidate } from "../../../types/promotion";

function makeCandidate(name: string, currency = "USD"): PromotionCandidate {
  return {
    name,
    markets: ["US"],
    capital_allocated: "10000",
    capital_currency: currency,
    pnl_30d: "-200",
    pnl_all_time: "500",
    criteria: {
      strategy_name: name,
      evaluated_at_asof: "2026-12-06",
      all_passed: false,
      criteria: [
        {
          name: "min_paper_days",
          threshold: 30,
          actual: 10,
          passed: false,
          reason: "needs 30 paper days",
        },
      ],
    },
  };
}

describe("PromoteModal", () => {
  it("labels capital in candidate currency and resets force override across candidates", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const candA = makeCandidate("alpha", "USD");
    const candB = makeCandidate("beta", "USD");

    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <PromoteModal candidate={candA} onClose={vi.fn()} />
      </QueryClientProvider>,
    );

    expect(screen.getByText(/Allocated live capital \(USD\)/)).toBeInTheDocument();

    const forceCheckbox = screen.getByRole("checkbox");
    expect(forceCheckbox).not.toBeChecked();
    fireEvent.click(forceCheckbox);
    expect(forceCheckbox).toBeChecked();

    rerender(
      <QueryClientProvider client={qc}>
        <PromoteModal candidate={candB} onClose={vi.fn()} />
      </QueryClientProvider>,
    );

    expect(screen.getByRole("checkbox")).not.toBeChecked();
  });
});
