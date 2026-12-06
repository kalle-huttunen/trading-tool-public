import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "danger" | "warning";

const VARIANT_CLASSES: Record<Variant, string> = {
  primary: "bg-accent text-accent-fg hover:brightness-110 disabled:opacity-50",
  secondary:
    "bg-surface-raised text-text border border-border-subtle hover:bg-surface disabled:opacity-50",
  danger: "bg-negative text-surface-sunken hover:brightness-110 disabled:opacity-50",
  warning: "bg-warning text-surface-sunken hover:brightness-110 disabled:opacity-50",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  children: ReactNode;
}

export function Button({
  variant = "secondary",
  className,
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      className={[
        "inline-flex items-center justify-center rounded-md px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed",
        VARIANT_CLASSES[variant],
        className ?? "",
      ]
        .join(" ")
        .trim()}
      {...rest}
    >
      {children}
    </button>
  );
}
