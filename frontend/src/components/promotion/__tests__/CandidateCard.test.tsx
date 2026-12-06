import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CandidateCard } from "../CandidateCard";
import type { PromotionCandidate } from "../../../types/promotion";

function makeCandidate(allPassed: boolean): PromotionCandidate {
  return {
    name: "alpha",
    markets: ["US"],
    capital_allocated: "10000",
    capital_currency: "EUR",
    pnl_30d: "500",
    pnl_all_time: "1500",
    criteria: {
      strategy_name: "alpha",
      evaluated_at_asof: "2026-05-15",
      all_passed: allPassed,
      criteria: [
        {
          name: "min_paper_days",
          threshold: 30,
          actual: allPassed ? 35 : 10,
          passed: allPassed,
          reason: allPassed ? null : "needs 30 paper days",
        },
      ],
    },
  };
}

describe("CandidateCard", () => {
  it("shows 'not ready' badge and renders failure reason inline", () => {
    render(
      <CandidateCard candidate={makeCandidate(false)} onPromote={vi.fn()} />,
    );
    expect(screen.getByText(/not ready/i)).toBeInTheDocument();
    expect(screen.getByText(/needs 30 paper days/i)).toBeInTheDocument();
  });

  it("renders 'ready' and fires onPromote when all passed", () => {
    const onPromote = vi.fn();
    render(<CandidateCard candidate={makeCandidate(true)} onPromote={onPromote} />);
    const button = screen.getByRole("button", { name: /promote to live/i });
    expect(button).not.toBeDisabled();
    button.click();
    expect(onPromote).toHaveBeenCalledTimes(1);
    expect(screen.getByText("ready")).toBeInTheDocument();
  });

  it("button stays clickable even when not ready (modal handles the force prompt)", () => {
    const onPromote = vi.fn();
    render(
      <CandidateCard candidate={makeCandidate(false)} onPromote={onPromote} />,
    );
    screen.getByRole("button", { name: /promote to live/i }).click();
    expect(onPromote).toHaveBeenCalledTimes(1);
  });
});
