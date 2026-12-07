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

function defaultCapital(candidate: PromotionCandidate | null): string {
  if (!candidate) return "5000";
  const n = Number(candidate.capital_allocated);
  if (Number.isFinite(n) && n > 0) return String(Math.round(n));
  return "5000";
}

export function PromoteModal({ candidate, onClose }: PromoteModalProps) {
  const promote = usePromote(candidate?.name ?? "");
  const [prevCandidateName, setPrevCandidateName] = useState<string | null>(
    null,
  );
  const [capital, setCapital] = useState("5000");
  const [force, setForce] = useState(false);

  const currentName = candidate?.name ?? null;
  if (currentName !== prevCandidateName) {
    setPrevCandidateName(currentName);
    setCapital(defaultCapital(candidate));
    setForce(false);
  }

  function handleClose() {
    setForce(false);
    promote.reset();
    onClose();
  }

  if (!candidate) {
    return (
      <Modal open={false} onClose={handleClose} title="">
        <div />
      </Modal>
    );
  }

  const passing = candidate.criteria.all_passed;
  const currency = candidate.capital_currency || "USD";
  const capitalNum = Number(capital);
  const validCapital = Number.isFinite(capitalNum) && capitalNum > 0;

  return (
    <Modal
      open={true}
      onClose={handleClose}
      title={`Promote ${candidate.name} to live`}
      footer={
        <>
          <Button
            variant="secondary"
            onClick={handleClose}
            disabled={promote.isPending}
          >
            Cancel
          </Button>
          <Button
            variant={force && !passing ? "danger" : "primary"}
            disabled={
              promote.isPending || !validCapital || (!passing && !force)
            }
            onClick={() =>
              promote.mutate(
                { capital_eur: capital, by: OPERATOR, force },
                { onSuccess: handleClose },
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
        This switches{" "}
        <span className="text-text font-medium">{candidate.name}</span> to{" "}
        <span className="text-accent font-medium">live</span> mode and spawns a
        shadow paper twin to track execution drift. The promotion is recorded in
        the audit log.
      </p>
      <label className="block mt-3">
        <span className="text-text-muted text-sm">
          Allocated live capital ({currency})
        </span>
        <input
          value={capital}
          onChange={(e) => setCapital(e.target.value)}
          className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          type="number"
          min="1"
          step="100"
        />
      </label>
      {!validCapital && capital.length > 0 ? (
        <p className="text-xs text-negative mt-1">
          Allocated capital must be greater than zero.
        </p>
      ) : null}
      {!passing ? (
        <label className="mt-3 flex items-start gap-2 text-sm cursor-pointer">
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
