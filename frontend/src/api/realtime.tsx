import { createContext, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

type RealtimeEvent = { type: string; key: string | null; at: string };

export type RealtimeStatus = "connecting" | "open" | "closed";

const RealtimeStatusContext = createContext<RealtimeStatus>("connecting");

export function useRealtimeStatus(): RealtimeStatus {
  return useContext(RealtimeStatusContext);
}

const EVENT_HANDLERS: Record<
  string,
  (e: RealtimeEvent, qc: QueryClient) => void
> = {
  snapshot_written: (e, qc) => {
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["strategies"] });
    if (e.key) qc.invalidateQueries({ queryKey: ["strategies", e.key] });
  },
  fills_polled: (_e, qc) => {
    qc.invalidateQueries({ queryKey: ["strategies"] });
  },
  strategy_halted: (e, qc) => {
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["strategies"] });
    if (e.key) qc.invalidateQueries({ queryKey: ["strategies", e.key] });
  },
  news_action_taken: (_e, qc) => {
    // Deprecated: bus now publishes ticker_quarantine_changed instead.
    // Keep for one-release-cycle compatibility; only refresh dashboard.
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  },
  ticker_quarantine_changed: (e, qc) => {
    if (e.key) {
      qc.invalidateQueries({ queryKey: ["strategies", e.key, "quarantines"] });
    }
    qc.invalidateQueries({ queryKey: ["dashboard", "summary"] });
  },
  system_kill_engaged: (_e, qc) => {
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["health"] });
    qc.invalidateQueries({ queryKey: ["settings"] });
    qc.invalidateQueries({ queryKey: ["strategies"] });
  },
  setting_changed: (e, qc) => {
    qc.invalidateQueries({ queryKey: ["settings"] });
    if (e.key) {
      qc.invalidateQueries({ queryKey: ["settings", "history", e.key] });
    }
    // /health surfaces live_trading_enabled (HealthPill's "· LIVE" chip
    // depends on it). Invalidate unconditionally — the cost is one extra
    // /health GET; the win is the chip flips instantly across tabs.
    qc.invalidateQueries({ queryKey: ["health"] });
  },
  universe_changed: (e, qc) => {
    if (e.key) {
      qc.invalidateQueries({ queryKey: ["universe", e.key] });
      qc.invalidateQueries({ queryKey: ["universe", e.key, "history"] });
    }
  },
};

export function RealtimeProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState<RealtimeStatus>("connecting");
  const hadDisconnect = useRef(false);

  useEffect(() => {
    const es = new EventSource(`${API_BASE}/events`);
    es.onopen = () => {
      setStatus("open");
      if (hadDisconnect.current) {
        hadDisconnect.current = false;
        qc.invalidateQueries();
      }
    };
    es.onerror = () => {
      hadDisconnect.current = true;
      setStatus("closed");
    };
    es.onmessage = (msg) => {
      try {
        const event = JSON.parse(msg.data) as RealtimeEvent;
        EVENT_HANDLERS[event.type]?.(event, qc);
      } catch {
        // Malformed payload — ignore.
      }
    };
    return () => {
      es.close();
      setStatus("closed");
    };
  }, [qc]);

  return (
    <RealtimeStatusContext.Provider value={status}>
      {children}
    </RealtimeStatusContext.Provider>
  );
}
