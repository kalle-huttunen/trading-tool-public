import { useId, useRef } from "react";
import type { KeyboardEvent, ReactNode } from "react";

export interface Tab {
  id: string;
  label: string;
  badge?: number | string;
  content: ReactNode;
}

interface TabsProps {
  tabs: Tab[];
  activeId: string;
  onChange: (id: string) => void;
}

export function Tabs({ tabs, activeId, onChange }: TabsProps) {
  const baseId = useId();
  const buttonRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const activeIndex = Math.max(
    0,
    tabs.findIndex((t) => t.id === activeId),
  );
  const active = tabs[activeIndex] ?? tabs[0];

  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (tabs.length === 0) return;
    let nextIdx: number | null = null;
    if (e.key === "ArrowRight") {
      nextIdx = (activeIndex + 1) % tabs.length;
    } else if (e.key === "ArrowLeft") {
      nextIdx = (activeIndex - 1 + tabs.length) % tabs.length;
    } else if (e.key === "Home") {
      nextIdx = 0;
    } else if (e.key === "End") {
      nextIdx = tabs.length - 1;
    }
    if (nextIdx !== null) {
      e.preventDefault();
      const target = tabs[nextIdx];
      if (target) {
        onChange(target.id);
        buttonRefs.current[nextIdx]?.focus();
      }
    }
  }

  return (
    <div className="space-y-4">
      <div
        role="tablist"
        onKeyDown={handleKeyDown}
        className="flex gap-1 border-b border-border-subtle overflow-x-auto"
      >
        {tabs.map((t, idx) => {
          const isActive = t.id === active?.id;
          const tabDomId = `${baseId}-tab-${t.id}`;
          const panelDomId = `${baseId}-panel-${t.id}`;
          return (
            <button
              key={t.id}
              ref={(el) => {
                buttonRefs.current[idx] = el;
              }}
              id={tabDomId}
              type="button"
              role="tab"
              tabIndex={isActive ? 0 : -1}
              aria-selected={isActive}
              aria-controls={panelDomId}
              onClick={() => onChange(t.id)}
              className={
                "px-3 py-2 text-sm border-b-2 -mb-px transition-colors whitespace-nowrap inline-flex items-center gap-1.5 " +
                (isActive
                  ? "border-accent text-accent font-medium"
                  : "border-transparent text-text-muted hover:text-text")
              }
            >
              <span>{t.label}</span>
              {t.badge !== undefined ? (
                <span className="rounded-full bg-surface-raised px-1.5 py-0.5 text-xs text-text-muted">
                  {t.badge}
                </span>
              ) : null}
            </button>
          );
        })}
      </div>
      {active ? (
        <div
          id={`${baseId}-panel-${active.id}`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${active.id}`}
        >
          {active.content}
        </div>
      ) : null}
    </div>
  );
}
