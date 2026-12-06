import type { ReactNode } from "react";

interface Tab {
  id: string;
  label: string;
  content: ReactNode;
}

interface TabsProps {
  tabs: Tab[];
  activeId: string;
  onChange: (id: string) => void;
}

export function Tabs({ tabs, activeId, onChange }: TabsProps) {
  const active = tabs.find((t) => t.id === activeId) ?? tabs[0];
  return (
    <div className="space-y-4">
      <div role="tablist" className="flex gap-1 border-b border-border-subtle">
        {tabs.map((t) => {
          const isActive = t.id === active?.id;
          return (
            <button
              key={t.id}
              role="tab"
              aria-selected={isActive}
              onClick={() => onChange(t.id)}
              className={
                "px-3 py-2 text-sm border-b-2 -mb-px transition-colors " +
                (isActive
                  ? "border-accent text-accent"
                  : "border-transparent text-text-muted hover:text-text")
              }
            >
              {t.label}
            </button>
          );
        })}
      </div>
      <div role="tabpanel">{active?.content}</div>
    </div>
  );
}
