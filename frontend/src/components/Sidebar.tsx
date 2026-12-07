import { NavLink } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Globe2,
  LayoutDashboard,
  ListChecks,
  PanelLeftClose,
  PanelLeftOpen,
  Rocket,
  Settings as SettingsIcon,
  type LucideIcon,
} from "lucide-react";

interface NavItem {
  to: string;
  label: string;
  Icon: LucideIcon;
  end?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Dashboard", Icon: LayoutDashboard, end: true },
  { to: "/strategies", label: "Strategies", Icon: Activity },
  { to: "/promotion", label: "Promotion", Icon: Rocket },
  { to: "/backtests", label: "Backtests", Icon: BarChart3 },
  { to: "/universe", label: "Universe", Icon: ListChecks },
  { to: "/markets", label: "Markets", Icon: Globe2 },
  { to: "/settings", label: "Settings", Icon: SettingsIcon },
];

interface SidebarProps {
  collapsed?: boolean;
  mobileOpen?: boolean;
  onToggleCollapse?: () => void;
  onCloseMobile?: () => void;
}

export function Sidebar({
  collapsed = false,
  mobileOpen = false,
  onToggleCollapse,
  onCloseMobile,
}: SidebarProps) {
  return (
    <>
      {mobileOpen ? (
        <div
          role="presentation"
          onClick={onCloseMobile}
          className="fixed inset-0 z-30 bg-surface-sunken/70 md:hidden"
        />
      ) : null}
      <aside
        className={[
          "border-r border-border-subtle bg-surface p-3 flex flex-col shrink-0 transition-all z-40",
          collapsed ? "w-16" : "w-52",
          mobileOpen
            ? "fixed inset-y-0 left-0 flex md:static"
            : "hidden md:flex",
        ].join(" ")}
      >
        <div className="flex items-center justify-between mb-6 px-1">
          <div className="text-text font-semibold text-base truncate">
            <span className="text-accent">▸</span>
            {collapsed ? null : <span> Trading Tool</span>}
          </div>
          {onToggleCollapse ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="hidden md:inline-flex rounded p-1 text-text-faint hover:text-text hover:bg-surface-raised"
            >
              {collapsed ? (
                <PanelLeftOpen size={15} />
              ) : (
                <PanelLeftClose size={15} />
              )}
            </button>
          ) : null}
        </div>
        <nav aria-label="Main navigation" className="flex flex-col gap-1">
          {NAV_ITEMS.map(({ to, label, Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              title={collapsed ? label : undefined}
              onClick={onCloseMobile}
              className={({ isActive }) =>
                [
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                  collapsed ? "justify-center" : "",
                  isActive
                    ? "bg-surface-raised text-accent font-medium"
                    : "text-text-muted hover:bg-surface-raised hover:text-text",
                ]
                  .join(" ")
                  .trim()
              }
            >
              <Icon size={16} className="shrink-0" />
              <span className={collapsed ? "sr-only" : ""}>{label}</span>
            </NavLink>
          ))}
        </nav>
      </aside>
    </>
  );
}
