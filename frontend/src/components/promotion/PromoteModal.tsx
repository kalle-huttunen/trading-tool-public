import { useState } from "react";
import type { PromotionCandidate } from "../../types/promotion";
import { Button } from "../Button";
import { Modal } from "../Modal";
import { usePromote } from "../../api/hooks/usePromotion";

interface PromoteModalProps {
  candidate: PromotionCandidate | null;
  onClose: () => void;
}

const OPERATOR = "ui-operator";

export function PromoteModal({ candidate, onClose }: PromoteModalProps) {
  const promote = usePromote(candidate?.name ?? "");
  const [capital, setCapital] = useState("5000");
  const [force, setForce] = useState(false);

  if (!candidate) {
    return (
      <Modal open={false} onClose={onClose} title="">
        <div />
      </Modal>
    );
  }

  const passing = candidate.criteria.all_passed;

  return (
    <Modal
      open={true}
      onClose={onClose}
      title={`Promote ${candidate.name} to live`}
      footer={
        <>
          <Button
            variant="secondary"
            onClick={onClose}
            disabled={promote.isPending}
          >
            Cancel
          </Button>
          <Button
            variant={force && !passing ? "danger" : "primary"}
            disabled={promote.isPending || !capital || (!passing && !force)}
            onClick={() =>
              promote.mutate(
                { capital_eur: capital, by: OPERATOR, force },
                { onSuccess: onClose },
              )
            }
          >
            {promote.isPending
              ? "Promoting…"
              : force && !passing
                ? "Force-promote (audited)"
                : "Confirm promotion"}
          </Button>
        </>
      }
    >
      <p>
        This will flip <span className="text-text">{candidate.name}</span> to{" "}
        <span className="text-accent">live</span> mode and spawn a paper twin
        to keep shadowing the strategy. The action is audited.
      </p>
      <label className="block mt-3">
        <span className="text-text-muted text-sm">Capital (EUR)</span>
        <input
          value={capital}
          onChange={(e) => setCapital(e.target.value)}
          className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          type="number"
          min="0"
        />
      </label>
      {!passing ? (
        <label className="mt-3 flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={force}
            onChange={(e) => setForce(e.target.checked)}
            className="mt-0.5"
          />
          <span className="text-text-muted">
            <span className="text-warning font-medium">Force-override:</span>{" "}
            promote despite failing criteria. The full evaluation snapshot is
            stored in the audit log.
          </span>
        </label>
      ) : null}
      {promote.isError ? (
        <p className="text-negative text-xs mt-2">
          {(promote.error as Error)?.message ?? "Promotion failed"}
        </p>
      ) : null}
    </Modal>
  );
}
