import { useState } from "react";
import { Button } from "../Button";
import { Modal } from "../Modal";
import { useDemote } from "../../api/hooks/usePromotion";

interface DemoteModalProps {
  strategyName: string;
  open: boolean;
  onClose: () => void;
}

const OPERATOR = "ui-operator";

export function DemoteModal({ strategyName, open, onClose }: DemoteModalProps) {
  const demote = useDemote(strategyName);
  const [reason, setReason] = useState("");
  const [closePositions, setClosePositions] = useState(false);

  function handleClose() {
    setReason("");
    setClosePositions(false);
    demote.reset();
    onClose();
  }

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title={`Demote ${strategyName} to paper`}
      footer={
        <>
          <Button
            variant="secondary"
            onClick={handleClose}
            disabled={demote.isPending}
          >
            Cancel
          </Button>
          <Button
            variant="warning"
            disabled={demote.isPending || reason.trim().length === 0}
            onClick={() =>
              demote.mutate(
                {
                  by: OPERATOR,
                  reason: reason.trim(),
                  close_positions: closePositions,
                },
                { onSuccess: handleClose },
              )
            }
          >
            {demote.isPending ? "Demoting…" : "Confirm demotion"}
          </Button>
        </>
      }
    >
      <p>
        This switches <span className="text-text font-medium">{strategyName}</span>{" "}
        from <span className="text-accent">live</span> back to{" "}
        <span className="text-text">paper</span> mode and records an audit entry
        in the promotion log.
      </p>
      <label className="block mt-3">
        <span className="text-text-muted text-sm">Reason</span>
        <input
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="Why is this strategy being demoted?"
          className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          required
        />
      </label>
      <label className="mt-3 flex items-start gap-2 text-sm cursor-pointer">
        <input
          type="checkbox"
          checked={closePositions}
          onChange={(e) => setClosePositions(e.target.checked)}
          className="mt-0.5"
        />
        <span className="text-text-muted">
          Zero out tracked live position rows in the local ledger (broker
          positions must still be reconciled separately if open).
        </span>
      </label>
      {demote.isError ? (
        <p className="text-negative text-xs mt-2">
          {(demote.error as Error)?.message ?? "Demotion failed"}
        </p>
      ) : null}
    </Modal>
  );
}
