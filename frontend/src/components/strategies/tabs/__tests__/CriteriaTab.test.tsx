import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CriteriaTab } from "../CriteriaTab";

const originalFetch = global.fetch;

afterEach(() => {
  global.fetch = originalFetch;
  vi.restoreAllMocks();
});

function wrap(children: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

describe("CriteriaTab", () => {
  it("renders each criterion with a pass/fail indicator", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          strategy_name: "alpha",
          evaluated_at_asof: "2026-05-15",
          all_passed: false,
          criteria: [
            {
              name: "min_paper_days",
              threshold: 30,
              actual: 12,
              passed: false,
              reason: null,
            },
            {
              name: "min_sharpe",
              threshold: 1.0,
              actual: 1.5,
              passed: true,
              reason: null,
            },
          ],
        }),
        { status: 200 },
      ),
    ) as unknown as typeof fetch;
    render(wrap(<CriteriaTab name="alpha" />));
    await waitFor(() =>
      expect(screen.getByText("min_paper_days")).toBeInTheDocument(),
    );
    expect(screen.getByText("min_sharpe")).toBeInTheDocument();
    expect(screen.getByText(/not ready/i)).toBeInTheDocument();
  });
});
