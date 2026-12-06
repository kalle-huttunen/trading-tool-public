import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";

import Settings from "../Settings";
import * as systemApi from "../../api/system";

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{ui}</QueryClientProvider>;
}

beforeEach(() => {
  vi.restoreAllMocks();
});

describe("Settings page", () => {
  it("renders read-only table + two writable forms + two history cards", async () => {
    vi.spyOn(systemApi, "fetchSettings").mockResolvedValue({
      values: [
        { key: "live_trading_enabled", value: "false", sensitive: false, writable: true, effective_source: "env", updated_by: null, updated_at: null },
        { key: "system_max_live_strategies", value: "3", sensitive: false, writable: true, effective_source: "env", updated_by: null, updated_at: null },
        { key: "frontend_origin", value: "http://localhost:5193", sensitive: false, writable: false, effective_source: "env", updated_by: null, updated_at: null },
        { key: "alpaca_api_key", value: "••• set", sensitive: true, writable: false, effective_source: "env", updated_by: null, updated_at: null },
      ],
    });
    vi.spyOn(systemApi, "fetchSettingsHistory").mockResolvedValue({ entries: [] });

    render(wrap(<Settings />));

    // Read-only table is present.
    expect(await screen.findByText("frontend_origin")).toBeInTheDocument();
    expect(screen.getByText("alpaca_api_key")).toBeInTheDocument();
    // Writable forms render labels (also appear in history card headers, so use getAllByText).
    expect(screen.getAllByText(/live trading enabled/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/max live strategies/i).length).toBeGreaterThanOrEqual(1);
    // History card headers (collapsed by default).
    expect(screen.getAllByText(/history/i).length).toBeGreaterThanOrEqual(2);
  });
});
