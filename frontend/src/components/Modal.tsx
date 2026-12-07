import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import type { ReactNode } from "react";

type ModalSize = "md" | "lg" | "xl";

const SIZE_CLASSES: Record<ModalSize, string> = {
  md: "max-w-md",
  lg: "max-w-2xl",
  xl: "max-w-4xl",
};

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  ariaLabel?: string;
  children: ReactNode;
  footer?: ReactNode;
  dismissable?: boolean;
  size?: ModalSize;
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Modal({
  open,
  onClose,
  title,
  ariaLabel,
  children,
  footer,
  dismissable = true,
  size = "md",
}: ModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    previousFocusRef.current = document.activeElement as HTMLElement | null;

    const dialog = dialogRef.current;
    if (dialog) {
      const autoFocused = dialog.querySelector<HTMLElement>("[autofocus]");
      const firstFocusable =
        autoFocused ?? dialog.querySelector<HTMLElement>(FOCUSABLE_SELECTOR);
      if (firstFocusable && !dialog.contains(document.activeElement)) {
        firstFocusable.focus();
      }
    }

    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape" && dismissable) {
        onClose();
        return;
      }
      if (e.key === "Tab" && dialogRef.current) {
        const nodes = Array.from(
          dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
        );
        if (nodes.length === 0) return;
        const first = nodes[0]!;
        const last = nodes[nodes.length - 1]!;
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      previousFocusRef.current?.focus?.();
    };
  }, [open, dismissable, onClose]);

  if (!open) return null;
  return (
    <div
      role="presentation"
      onClick={dismissable ? onClose : undefined}
      className="fixed inset-0 z-50 flex items-center justify-center bg-surface-sunken/80 backdrop-blur-sm p-4"
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={ariaLabel ?? title}
        onClick={(e) => e.stopPropagation()}
        className={`w-full ${SIZE_CLASSES[size]} max-h-[90vh] flex flex-col rounded-lg border border-border-subtle bg-surface p-5 shadow-xl space-y-3`}
      >
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-text">{title}</h2>
          {dismissable ? (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close dialog"
              className="rounded p-1 text-text-muted hover:text-text hover:bg-surface-raised"
            >
              <X size={16} />
            </button>
          ) : null}
        </div>
        <div className="text-sm text-text-muted overflow-y-auto min-h-0 flex-1">
          {children}
        </div>
        {footer ? (
          <div className="flex items-center justify-end gap-2 pt-2 border-t border-border-subtle">
            {footer}
          </div>
        ) : null}
      </div>
    </div>
  );
}
