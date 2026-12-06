import { useEffect } from "react";
import type { ReactNode } from "react";

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
  /**
   * When false, the modal cannot be dismissed via Escape key or
   * backdrop click — only by an explicit action inside the body
   * (e.g., a Cancel button calling onClose itself). Default true.
   */
  dismissable?: boolean;
}

export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
  dismissable = true,
}: ModalProps) {
  useEffect(() => {
    if (!open || !dismissable) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, dismissable, onClose]);

  if (!open) return null;
  return (
    <div
      role="presentation"
      onClick={dismissable ? onClose : undefined}
      className="fixed inset-0 z-50 flex items-center justify-center bg-surface-sunken/80 backdrop-blur-sm"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md rounded-lg border border-border-subtle bg-surface p-4 shadow-xl space-y-3"
      >
        <h2 className="text-lg font-semibold text-text">{title}</h2>
        <div className="text-sm text-text-muted">{children}</div>
        {footer ? (
          <div className="flex items-center justify-end gap-2 pt-2">
            {footer}
          </div>
        ) : null}
      </div>
    </div>
  );
}
