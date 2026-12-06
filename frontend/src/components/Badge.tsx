import type { ReactNode } from "react";

type Variant = "ok" | "warn" | "error" | "neutral";

const VARIANT_CLASSES: Record<Variant, string> = {
  ok: "bg-positive/15 text-positive ring-1 ring-positive/30",
  warn: "bg-warning/15 text-warning ring-1 ring-warning/30",
  error: "bg-negative/15 text-negative ring-1 ring-negative/30",
  neutral: "bg-surface-raised text-text-muted ring-1 ring-border-subtle",
};

interface BadgeProps {
  variant?: Variant;
  children: ReactNode;
}

export function Badge({ variant = "neutral", children }: BadgeProps) {
  return (
    <span
      className={[
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium",
        VARIANT_CLASSES[variant],
      ].join(" ")}
    >
      {children}
    </span>
  );
}
