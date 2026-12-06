import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// recharts uses ResizeObserver via <ResponsiveContainer>; jsdom lacks it.
class _MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
if (typeof globalThis.ResizeObserver === "undefined") {
  (globalThis as unknown as { ResizeObserver: typeof _MockResizeObserver }).ResizeObserver =
    _MockResizeObserver;
}

afterEach(() => {
  cleanup();
});
