import { useState } from "react";
import { Button } from "../Button";
import { Modal } from "../Modal";
import type { StrategyMode } from "../../types/strategies";
import {
  useHaltStrategy,
  useUnhaltStrategy,
} from "../../api/hooks/useStrategyMutations";

interface HaltButtonProps {
  strategyName: string;
  isHalted: boolean;
  mode?: StrategyMode;
  haltedReason?: string | null;
}

const OPERATOR = "ui-operator";

export function HaltButton({
  strategyName,
  isHalted,
  mode = "paper",
  haltedReason,
}: HaltButtonProps) {
  const halt = useHaltStrategy(strategyName);
  const unhalt = useUnhaltStrategy(strategyName);
  const [reason, setReason] = useState("");
  const [confirmUnhalt, setConfirmUnhalt] = useState(false);

  const error = (halt.error ?? unhalt.error) as Error | null;

  if (isHalted) {
    return (
      <div className="flex flex-col items-end gap-1">
        <Button
          variant="secondary"
          disabled={unhalt.isPending}
          onClick={() => {
            if (mode === "live") {
              setConfirmUnhalt(true);
            } else {
              unhalt.mutate({ by: OPERATOR });
            }
          }}
        >
          {unhalt.isPending ? "Unhalting…" : "Unhalt"}
        </Button>
        {error ? (
          <span className="text-xs text-negative">{error.message}</span>
        ) : null}
        <Modal
          open={confirmUnhalt}
          onClose={() => setConfirmUnhalt(false)}
          title={`Resume live strategy ${strategyName}?`}
          footer={
            <>
              <Button
                variant="secondary"
                onClick={() => setConfirmUnhalt(false)}
                disabled={unhalt.isPending}
              >
                Cancel
              </Button>
              <Button
                variant="warning"
                disabled={unhalt.isPending}
                onClick={() =>
                  unhalt.mutate(
                    { by: OPERATOR },
                    { onSuccess: () => setConfirmUnhalt(false) },
                  )
                }
              >
                {unhalt.isPending ? "Resuming…" : "Confirm unhalt"}
              </Button>
            </>
          }
        >
          <p className="text-text">
            This will re-enable <strong className="text-accent">live</strong>{" "}
            order generation for {strategyName}.
          </p>
          {haltedReason ? (
            <p className="mt-2 rounded border border-border-subtle bg-surface-raised p-2 text-xs text-warning">
              Halt reason: {haltedReason}
            </p>
          ) : null}
        </Modal>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex items-center gap-2">
        <input
          aria-label="Halt reason"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          className="rounded-md border border-border-subtle bg-surface-raised px-2.5 py-1.5 text-sm text-text w-48 placeholder:text-text-faint"
          placeholder="Halt reason (optional)"
        />
        <Button
          variant="danger"
          disabled={halt.isPending}
          onClick={() =>
            halt.mutate({
              reason: reason.trim() || "operator action",
              by: OPERATOR,
            })
          }
        >
          {halt.isPending ? "Halting…" : "Halt"}
        </Button>
      </div>
      {error ? (
        <span className="text-xs text-negative">{error.message}</span>
      ) : null}
    </div>
  );
}
