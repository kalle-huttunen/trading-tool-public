import type { HTMLAttributes, ReactNode } from "react";

interface CardProps extends Omit<HTMLAttributes<HTMLDivElement>, "title"> {
  title?: ReactNode;
  right?: ReactNode;
  children: ReactNode;
}

export function Card({ title, right, children, className, ...rest }: CardProps) {
  return (
    <div
      className={[
        "rounded-lg border border-border-subtle bg-surface p-4",
        className ?? "",
      ]
        .join(" ")
        .trim()}
      {...rest}
    >
      {(title || right) && (
        <div className="flex items-center justify-between mb-3">
          {title ? (
            <h2 className="text-sm font-semibold text-text">{title}</h2>
          ) : (
            <span />
          )}
          {right ? <div className="text-xs text-text-muted">{right}</div> : null}
        </div>
      )}
      {children}
    </div>
  );
}
