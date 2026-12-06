import { NavLink } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Globe2,
  LayoutDashboard,
  ListChecks,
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

export function Sidebar() {
  return (
    <aside className="w-56 border-r border-border-subtle bg-surface p-4 flex flex-col">
      <div className="text-text font-semibold text-lg mb-6">
        <span className="text-accent">▸</span> Trading Tool
      </div>
      <nav className="flex flex-col gap-1">
        {NAV_ITEMS.map(({ to, label, Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              [
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                isActive
                  ? "bg-surface-raised text-accent"
                  : "text-text-muted hover:bg-surface-raised hover:text-text",
              ].join(" ")
            }
          >
            <Icon size={16} />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
