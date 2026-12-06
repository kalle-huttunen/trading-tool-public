import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { UniverseHistoryCard } from "../UniverseHistoryCard";
import * as universeApi from "../../../api/universe";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{ui}</QueryClientProvider>;
}

describe("UniverseHistoryCard", () => {
  it("collapsed by default; expanding triggers fetch and renders entries", async () => {
    const spy = vi.spyOn(universeApi, "fetchUniverseHistory").mockResolvedValue({
      entries: [
        {
          id: 2,
          market_code: "US",
          ticker: "VOO",
          action: "add",
          changed_at: "2026-05-16T10:00:00Z",
          changed_by: "kalle",
          reason: "added",
        },
        {
          id: 1,
          market_code: "US",
          ticker: "VOO",
          action: "remove",
          changed_at: "2026-05-16T09:00:00Z",
          changed_by: "kalle",
          reason: "removed",
        },
      ],
    });

    render(wrap(<UniverseHistoryCard market="US" />));
    expect(spy).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /history/i }));

    await waitFor(() => expect(spy).toHaveBeenCalledWith("US", 50));
    await waitFor(() => {
      expect(screen.getAllByText(/VOO/i).length).toBeGreaterThanOrEqual(2);
    });
    // newest first
    expect(screen.getByText("added")).toBeInTheDocument();
    expect(screen.getByText("removed")).toBeInTheDocument();
  });

  it("renders 'No history yet' when entries is empty after expand", async () => {
    vi.spyOn(universeApi, "fetchUniverseHistory").mockResolvedValue({
      entries: [],
    });
    render(wrap(<UniverseHistoryCard market="US" />));
    fireEvent.click(screen.getByRole("button", { name: /history/i }));
    await waitFor(() => {
      expect(screen.getByText(/no history yet/i)).toBeInTheDocument();
    });
  });
});
