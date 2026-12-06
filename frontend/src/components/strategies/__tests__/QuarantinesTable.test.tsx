import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { QuarantinesTable } from "../QuarantinesTable";
import type { TickerQuarantine } from "../../../types/quarantines";

const sample: TickerQuarantine[] = [
  {
    id: 1,
    strategy_name: "s_one",
    ticker: "TLT",
    started_at: "2026-05-18T12:00:00Z",
    expires_at: "2026-05-19T12:00:00Z",
    source: "news",
    reason: "news event x",
    news_event_id: null,
  },
];

describe("QuarantinesTable", () => {
  it("renders a row per quarantine", () => {
    render(<QuarantinesTable items={sample} />);
    expect(screen.getByText("TLT")).toBeInTheDocument();
    expect(screen.getByText(/news event x/)).toBeInTheDocument();
  });

  it("renders empty state when items is empty", () => {
    render(<QuarantinesTable items={[]} />);
    expect(screen.getByText(/no active quarantines/i)).toBeInTheDocument();
  });
});
