import { useState } from "react";
import { Modal } from "../Modal";
import { Button } from "../Button";

export type AcknowledgeModalVariant = "red" | "yellow";

type Props = {
  open: boolean;
  title: string;
  body: string;
  acknowledgement: string;
  variant: AcknowledgeModalVariant;
  onConfirm: () => void;
  onCancel: () => void;
};

export function AcknowledgeModal({
  open,
  title,
  body,
  acknowledgement,
  variant,
  onConfirm,
  onCancel,
}: Props) {
  const [acked, setAcked] = useState(false);

  if (!open) return null;

  function handleConfirm() {
    setAcked(false);
    onConfirm();
  }

  function handleCancel() {
    setAcked(false);
    onCancel();
  }

  const buttonVariant = variant === "red" ? "danger" : "warning";

  return (
    // dismissable=false: Escape key and backdrop click are disabled because
    // safety-critical confirmations should only resolve via an explicit
    // Cancel or Confirm click.
    <Modal
      open={open}
      onClose={onCancel}
      dismissable={false}
      title={title}
      footer={
        <>
          <Button variant="secondary" onClick={handleCancel}>
            Cancel
          </Button>
          <Button
            variant={buttonVariant}
            disabled={!acked}
            onClick={handleConfirm}
          >
            Confirm
          </Button>
        </>
      }
    >
      <p className="mb-4">{body}</p>
      <label className="flex items-center gap-2 text-sm text-text cursor-pointer">
        <input
          type="checkbox"
          checked={acked}
          onChange={(e) => setAcked(e.target.checked)}
        />
        {acknowledgement}
      </label>
    </Modal>
  );
}
