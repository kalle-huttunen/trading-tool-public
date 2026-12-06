import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi } from "vitest";

import { SettingsHistoryCard } from "../SettingsHistoryCard";
import * as systemApi from "../../../api/system";

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{ui}</QueryClientProvider>;
}

describe("SettingsHistoryCard", () => {
  it("renders empty state when no entries", async () => {
    vi.spyOn(systemApi, "fetchSettingsHistory").mockResolvedValue({ entries: [] });
    render(
      wrap(<SettingsHistoryCard settingKey="live_trading_enabled" label="Live trading" />),
    );
    fireEvent.click(await screen.findByRole("button", { name: /live trading/i }));
    expect(await screen.findByText(/no changes yet/i)).toBeInTheDocument();
  });

  it("renders rows when entries exist", async () => {
    vi.spyOn(systemApi, "fetchSettingsHistory").mockResolvedValue({
      entries: [
        {
          id: 2, key: "live_trading_enabled",
          old_value: { enabled: false }, new_value: { enabled: true },
          changed_at: "2026-05-16T12:00:00Z", changed_by: "kalle",
          reason: "enable for smoke",
        },
      ],
    });
    render(
      wrap(<SettingsHistoryCard settingKey="live_trading_enabled" label="Live trading" />),
    );
    fireEvent.click(await screen.findByRole("button", { name: /live trading/i }));
    expect(await screen.findByText(/enable for smoke/)).toBeInTheDocument();
    expect(screen.getByText(/kalle/)).toBeInTheDocument();
  });

  it("starts collapsed and toggles on header click", async () => {
    vi.spyOn(systemApi, "fetchSettingsHistory").mockResolvedValue({ entries: [] });
    render(
      wrap(<SettingsHistoryCard settingKey="live_trading_enabled" label="Live trading" />),
    );
    expect(screen.queryByText(/no changes yet/i)).not.toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: /live trading/i }));
    expect(await screen.findByText(/no changes yet/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /live trading/i }));
    expect(screen.queryByText(/no changes yet/i)).not.toBeInTheDocument();
  });
});
