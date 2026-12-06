import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HaltButton } from "../HaltButton";

const originalFetch = global.fetch;

afterEach(() => {
  global.fetch = originalFetch;
  vi.restoreAllMocks();
});

function wrap(children: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

describe("HaltButton", () => {
  it("posts /halt when not halted", async () => {
    const fetchSpy = vi
      .fn()
      .mockResolvedValue(new Response(null, { status: 204 }));
    global.fetch = fetchSpy as unknown as typeof fetch;
    render(wrap(<HaltButton strategyName="alpha" isHalted={false} />));
    await userEvent.click(screen.getByRole("button", { name: /halt/i }));
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const url = String(fetchSpy.mock.calls[0]?.[0] ?? "");
    expect(url).toContain("/strategies/alpha/halt");
  });

  it("posts /unhalt when halted", async () => {
    const fetchSpy = vi
      .fn()
      .mockResolvedValue(new Response(null, { status: 204 }));
    global.fetch = fetchSpy as unknown as typeof fetch;
    render(wrap(<HaltButton strategyName="alpha" isHalted={true} />));
    await userEvent.click(screen.getByRole("button", { name: /unhalt/i }));
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const url = String(fetchSpy.mock.calls[0]?.[0] ?? "");
    expect(url).toContain("/strategies/alpha/unhalt");
  });
});
