import { useState } from "react";
import { Button } from "../Button";
import { useRemoveTicker } from "../../api/hooks/useUniverse";
import { ApiError } from "../../api/_base";
import type { UniverseEntry } from "../../types/system";

const LOCAL_STORAGE_KEY = "universe.changed_by";

type Props = {
  market: string;
  entry: UniverseEntry;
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
    if (body && typeof body.detail === "object" && body.detail !== null) {
      const nested = body.detail as { conflicting_strategies?: unknown };
      if (Array.isArray(nested.conflicting_strategies)) {
        return `Used by ${nested.conflicting_strategies.join(", ")}`;
      }
    }
    if (body && typeof body.detail === "string") return body.detail;
  }
  return (err as Error)?.message ?? "Unknown error";
}

export function UniverseRow({ market, entry }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [changedBy, setChangedBy] = useState(readChangedBy);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const mutation = useRemoveTicker(market);

  const usedByLabel =
    entry.used_by.length > 0
      ? `Used by ${entry.used_by.join(", ")}`
      : "Not referenced by any strategy";

  const submit = async () => {
    setError(null);
    const trimmedActor = changedBy.trim();
    try {
      await mutation.mutateAsync({
        ticker: entry.ticker,
        body: { changed_by: trimmedActor, reason: reason.trim() },
      });
      persistChangedBy(trimmedActor);
      setConfirming(false);
      setReason("");
    } catch (err) {
      setError(formatError(err));
    }
  };

  return (
    <>
      <tr
        data-testid={`universe-row-${entry.ticker}`}
        className="border-t border-border-subtle"
      >
        <td className="px-3 py-2 text-text font-mono font-medium">
          {entry.ticker}
        </td>
        <td className="px-3 py-2 text-right text-text-muted">
          {entry.bar_count}
        </td>
        <td className="px-3 py-2 text-text-muted">
          {entry.last_ingest_at ?? "—"}
        </td>
        <td className="px-3 py-2 text-text-muted">
          {entry.used_by.join(", ") || "—"}
        </td>
        <td className="px-3 py-2 text-right">
          <Button
            type="button"
            variant="secondary"
            onClick={() => setConfirming(true)}
            disabled={!entry.allow_remove}
            title={usedByLabel}
            className="px-2 py-1 text-xs"
          >
            Remove
          </Button>
        </td>
      </tr>
      {confirming && (
        <tr className="border-t border-border-subtle">
          <td colSpan={5} className="bg-surface-raised p-4">
            <div
              className="space-y-3"
              role="dialog"
              aria-label="confirm remove"
            >
              <p className="text-text text-sm">
                Confirm remove{" "}
                <span className="font-semibold font-mono">{entry.ticker}</span>
              </p>
              <div className="flex flex-wrap gap-2">
                <input
                  placeholder="Who?"
                  aria-label="who"
                  value={changedBy}
                  onChange={(e) => setChangedBy(e.target.value)}
                  className="bg-surface border border-border-subtle rounded-md px-2.5 py-1.5 text-sm text-text w-48"
                />
                <input
                  placeholder="Reason"
                  aria-label="reason"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="bg-surface border border-border-subtle rounded-md px-2.5 py-1.5 text-sm text-text w-72"
                />
              </div>
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="danger"
                  onClick={submit}
                  disabled={
                    mutation.isPending ||
                    !changedBy.trim() ||
                    !reason.trim()
                  }
                >
                  {mutation.isPending ? "Removing…" : "Confirm remove"}
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => {
                    setConfirming(false);
                    setError(null);
                  }}
                >
                  Cancel
                </Button>
              </div>
              {error && <p className="text-sm text-negative">{error}</p>}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
