import { useState } from "react";
import type { FormEvent } from "react";
import { useAddTicker } from "../../api/hooks/useUniverse";
import { ApiError } from "../../api/_base";

const LOCAL_STORAGE_KEY = "universe.changed_by";

type Props = {
  market: string;
  onClose: () => void;
};

function readChangedBy(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(LOCAL_STORAGE_KEY) ?? "";
}

function persistChangedBy(value: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(LOCAL_STORAGE_KEY, value);
}

function formatError(err: unknown): string {
  if (err instanceof ApiError) {
    const body = err.body as { detail?: unknown } | null;
    if (body && typeof body.detail === "string") return body.detail;
  }
  return (err as Error)?.message ?? "Unknown error";
}

export function UniverseAddModal({ market, onClose }: Props) {
  const [ticker, setTicker] = useState("");
  const [changedBy, setChangedBy] = useState(readChangedBy);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const mutation = useAddTicker(market);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const trimmedActor = changedBy.trim();
    try {
      await mutation.mutateAsync({
        ticker: ticker.trim().toUpperCase(),
        changed_by: trimmedActor,
        reason: reason.trim(),
      });
      persistChangedBy(trimmedActor);
      onClose();
    } catch (err) {
      setError(formatError(err));
    }
  };

  return (
    <div
      className="fixed inset-0 bg-black/60 flex items-center justify-center z-50"
      role="dialog"
      aria-label={`Add symbol to ${market}`}
    >
      <form
        onSubmit={handleSubmit}
        className="bg-surface border border-border-subtle rounded-lg p-6 w-96 space-y-4"
      >
        <h2 className="text-lg font-semibold text-text">Add ticker to {market}</h2>

        <label className="block">
          <span className="text-sm text-text-muted">Ticker</span>
          <input
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            className="mt-1 w-full bg-bg border border-border-subtle rounded px-2 py-1 text-text"
            aria-label="ticker"
            autoFocus
            required
          />
        </label>

        <label className="block">
          <span className="text-sm text-text-muted">Who is making the change?</span>
          <input
            value={changedBy}
            onChange={(e) => setChangedBy(e.target.value)}
            className="mt-1 w-full bg-bg border border-border-subtle rounded px-2 py-1 text-text"
            aria-label="who"
            required
          />
        </label>

        <label className="block">
          <span className="text-sm text-text-muted">Reason</span>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="mt-1 w-full bg-bg border border-border-subtle rounded px-2 py-1 text-text"
            aria-label="reason"
            required
          />
        </label>

        {error && <p className="text-sm text-danger">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="px-3 py-1 rounded border border-border-subtle text-text-muted hover:bg-bg"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="px-3 py-1 rounded bg-accent text-bg disabled:opacity-50"
          >
            {mutation.isPending ? "Adding…" : "Add"}
          </button>
        </div>
      </form>
    </div>
  );
}
