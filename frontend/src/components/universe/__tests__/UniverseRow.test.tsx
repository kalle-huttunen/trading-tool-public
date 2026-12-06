import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { UniverseRow } from "../UniverseRow";
import * as universeApi from "../../../api/universe";
import { ApiError } from "../../../api/_base";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={qc}>
      <table>
        <tbody>{ui}</tbody>
      </table>
    </QueryClientProvider>
  );
}

describe("UniverseRow", () => {
  it("disables remove + shows used_by in tooltip when allow_remove=false", () => {
    render(
      wrap(
        <UniverseRow
          market="US"
          entry={{
            ticker: "SPY",
            last_ingest_at: "2026-05-15",
            bar_count: 273,
            used_by: ["dual_momentum_weekly"],
            allow_remove: false,
          }}
        />,
      ),
    );
    const removeBtn = screen.getByRole("button", { name: /remove/i });
    expect(removeBtn).toBeDisabled();
    expect(removeBtn).toHaveAttribute(
      "title",
      expect.stringContaining("dual_momentum_weekly"),
    );
  });

  it("opens confirm popover when remove is clicked on an allowed row", () => {
    render(
      wrap(
        <UniverseRow
          market="US"
          entry={{
            ticker: "VOO",
            last_ingest_at: null,
            bar_count: 0,
            used_by: [],
            allow_remove: true,
          }}
        />,
      ),
    );
    fireEvent.click(screen.getByRole("button", { name: /remove/i }));
    expect(screen.getByRole("dialog", { name: /confirm remove/i })).toBeInTheDocument();
  });

  it("renders the 409 conflict error from the server", async () => {
    vi.spyOn(universeApi, "removeTicker").mockRejectedValue(
      new ApiError("HTTP 409", 409, {
        detail: {
          code: "ticker_in_use",
          conflicting_strategies: ["dual_momentum_weekly"],
        },
      }),
    );
    render(
      wrap(
        <UniverseRow
          market="US"
          entry={{
            ticker: "VOO",
            last_ingest_at: null,
            bar_count: 0,
            used_by: [],
            allow_remove: true,
          }}
        />,
      ),
    );
    fireEvent.click(screen.getByRole("button", { name: /remove/i }));
    fireEvent.change(screen.getByLabelText(/who/i), { target: { value: "kalle" } });
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "test" } });
    fireEvent.click(screen.getByRole("button", { name: /^confirm remove$/i }));

    await waitFor(() => {
      expect(screen.getByText(/dual_momentum_weekly/i)).toBeInTheDocument();
    });
  });
});
