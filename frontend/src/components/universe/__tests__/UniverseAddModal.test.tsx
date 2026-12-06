import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { UniverseAddModal } from "../UniverseAddModal";
import * as universeApi from "../../../api/universe";
import { ApiError } from "../../../api/_base";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{ui}</QueryClientProvider>;
}

describe("UniverseAddModal", () => {
  it("submits the add request on confirm", async () => {
    const spy = vi.spyOn(universeApi, "addTicker").mockResolvedValue({
      ticker: {
        ticker: "VOO",
        last_ingest_at: null,
        bar_count: 0,
        used_by: [],
        allow_remove: true,
      },
      history_entry: {
        id: 1,
        market_code: "US",
        ticker: "VOO",
        action: "add",
        changed_at: "2026-05-16T00:00:00Z",
        changed_by: "kalle",
        reason: "test",
      },
    });
    const onClose = vi.fn();
    render(wrap(<UniverseAddModal market="US" onClose={onClose} />));

    fireEvent.change(screen.getByLabelText(/ticker/i), { target: { value: "VOO" } });
    fireEvent.change(screen.getByLabelText(/who/i), { target: { value: "kalle" } });
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "test" } });
    fireEvent.click(screen.getByRole("button", { name: /^add$/i }));

    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith("US", {
        ticker: "VOO",
        changed_by: "kalle",
        reason: "test",
      });
    });
    expect(onClose).toHaveBeenCalled();
  });

  it("renders the 422 error message inline", async () => {
    vi.spyOn(universeApi, "addTicker").mockRejectedValue(
      new ApiError("HTTP 422", 422, { detail: "ticker_not_found" }),
    );
    render(wrap(<UniverseAddModal market="US" onClose={vi.fn()} />));

    fireEvent.change(screen.getByLabelText(/ticker/i), { target: { value: "ZZZZ" } });
    fireEvent.change(screen.getByLabelText(/who/i), { target: { value: "kalle" } });
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "typo" } });
    fireEvent.click(screen.getByRole("button", { name: /^add$/i }));

    await screen.findByText(/ticker_not_found/i);
  });

  it("renders the 409 duplicate error inline", async () => {
    vi.spyOn(universeApi, "addTicker").mockRejectedValue(
      new ApiError("HTTP 409", 409, { detail: "ticker_already_in_universe" }),
    );
    render(wrap(<UniverseAddModal market="US" onClose={vi.fn()} />));

    fireEvent.change(screen.getByLabelText(/ticker/i), { target: { value: "SPY" } });
    fireEvent.change(screen.getByLabelText(/who/i), { target: { value: "kalle" } });
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "dup" } });
    fireEvent.click(screen.getByRole("button", { name: /^add$/i }));

    await screen.findByText(/already_in_universe/i);
  });
});
