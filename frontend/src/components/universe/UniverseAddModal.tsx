import { useState } from "react";
import type { FormEvent } from "react";
import { Button } from "../Button";
import { Modal } from "../Modal";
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
    <Modal
      open={true}
      onClose={onClose}
      title={`Add ticker to ${market}`}
      ariaLabel={`Add symbol to ${market}`}
    >
      <form onSubmit={handleSubmit} className="space-y-3">
        <label className="block">
          <span className="text-sm text-text-muted">Ticker</span>
          <input
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            className="mt-1 w-full bg-surface-raised border border-border-subtle rounded-md px-3 py-1.5 text-text font-mono uppercase"
            aria-label="ticker"
            autoFocus
            required
          />
        </label>

        <label className="block">
          <span className="text-sm text-text-muted">
            Who is making the change?
          </span>
          <input
            value={changedBy}
            onChange={(e) => setChangedBy(e.target.value)}
            className="mt-1 w-full bg-surface-raised border border-border-subtle rounded-md px-3 py-1.5 text-text"
            aria-label="who"
            required
          />
        </label>

        <label className="block">
          <span className="text-sm text-text-muted">Reason</span>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="mt-1 w-full bg-surface-raised border border-border-subtle rounded-md px-3 py-1.5 text-text"
            aria-label="reason"
            required
          />
        </label>

        {error && <p className="text-sm text-negative">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            variant="primary"
            disabled={mutation.isPending}
          >
            {mutation.isPending ? "Adding…" : "Add"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
