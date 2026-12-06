import { render, act, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

import { RealtimeProvider, useRealtimeStatus } from "../realtime";

class MockEventSource {
  static instances: MockEventSource[] = [];
  url: string;
  readyState = 0; // CONNECTING
  onmessage: ((e: MessageEvent) => void) | null = null;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
    queueMicrotask(() => {
      this.readyState = 1; // OPEN
      this.onopen?.();
    });
  }

  emit(event: { type: string; key: string | null; at: string }) {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(event) }));
  }

  close() {
    this.closed = true;
    this.readyState = 2; // CLOSED
  }
}

beforeEach(() => {
  MockEventSource.instances = [];
  vi.stubGlobal("EventSource", MockEventSource);
});

afterEach(() => {
  vi.restoreAllMocks();
});

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const spy = vi.spyOn(qc, "invalidateQueries");
  const { unmount } = render(
    <QueryClientProvider client={qc}>
      <RealtimeProvider>
        <div>child</div>
      </RealtimeProvider>
    </QueryClientProvider>,
  );
  return { qc, spy, unmount, es: () => MockEventSource.instances[0]! };
}

describe("RealtimeProvider — handler map", () => {
  it("invalidates dashboard + strategies + per-strategy on snapshot_written", async () => {
    const { spy, es } = setup();
    await waitFor(() => expect(es()).toBeDefined());
    act(() => es().emit({ type: "snapshot_written", key: "ref", at: "2026-05-16T12:00:00Z" }));
    expect(spy).toHaveBeenCalledWith({ queryKey: ["dashboard"] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["strategies"] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["strategies", "ref"] });
  });

  it("invalidates strategies on fills_polled", async () => {
    const { spy, es } = setup();
    await waitFor(() => expect(es()).toBeDefined());
    act(() => es().emit({ type: "fills_polled", key: null, at: "x" }));
    expect(spy).toHaveBeenCalledWith({ queryKey: ["strategies"] });
  });

  it("invalidates dashboard + strategies + per-strategy on strategy_halted", async () => {
    const { spy, es } = setup();
    await waitFor(() => expect(es()).toBeDefined());
    act(() => es().emit({ type: "strategy_halted", key: "ref", at: "x" }));
    expect(spy).toHaveBeenCalledWith({ queryKey: ["dashboard"] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["strategies"] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["strategies", "ref"] });
  });

  it("invalidates dashboard + health on system_kill_engaged", async () => {
    const { spy, es } = setup();
    await waitFor(() => expect(es()).toBeDefined());
    act(() => es().emit({ type: "system_kill_engaged", key: null, at: "x" }));
    expect(spy).toHaveBeenCalledWith({ queryKey: ["dashboard"] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["health"] });
  });

  it("invalidates settings + history + health on setting_changed", async () => {
    const { spy, es } = setup();
    await waitFor(() => expect(es()).toBeDefined());
    act(() => es().emit({ type: "setting_changed", key: "live_trading_enabled", at: "x" }));
    expect(spy).toHaveBeenCalledWith({ queryKey: ["settings"] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["settings", "history", "live_trading_enabled"] });
    // /health is invalidated too because HealthPill's "· LIVE" chip
    // depends on data.live_trading_enabled.
    expect(spy).toHaveBeenCalledWith({ queryKey: ["health"] });
  });

  it("ignores unknown event types without crashing", async () => {
    const { spy, es } = setup();
    await waitFor(() => expect(es()).toBeDefined());
    act(() => es().emit({ type: "something_new", key: null, at: "x" }));
    expect(spy).not.toHaveBeenCalled();
  });

  it("closes the EventSource on unmount", async () => {
    const { unmount, es } = setup();
    await waitFor(() => expect(es()).toBeDefined());
    expect(es().closed).toBe(false);
    unmount();
    expect(es().closed).toBe(true);
  });

  it("exposes 'open' status once EventSource opens", async () => {
    function StatusReader() {
      const status = useRealtimeStatus();
      return <span data-testid="status">{status}</span>;
    }
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { findByTestId } = render(
      <QueryClientProvider client={qc}>
        <RealtimeProvider>
          <StatusReader />
        </RealtimeProvider>
      </QueryClientProvider>,
    );
    const status = await findByTestId("status");
    await waitFor(() => expect(status.textContent).toBe("open"));
  });
});
