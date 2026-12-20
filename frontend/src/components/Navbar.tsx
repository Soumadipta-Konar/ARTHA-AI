import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Cpu,
  FlaskConical,
  GitBranch,
  Layers,
  Menu,
  MessageSquare,
  Store,
  X,
} from "lucide-react";
import { useViewerRole } from "../context/RoleContext";
import type { HealthStatus } from "../types/api";

interface NavbarProps {
  health?: HealthStatus | null;
}

export function Navbar({ health }: NavbarProps) {
  const location = useLocation();
  const { role, account, logout } = useViewerRole();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems = [
    { to: "/", label: "Overview", icon: Layers },
    { to: "/marketplace", label: "Marketplace", icon: Store },
    { to: "/arena", label: "Arena", icon: MessageSquare },
    { to: "/graph", label: "Graph", icon: GitBranch },
    { to: "/observatory", label: "Observatory", icon: Cpu },
    { to: "/strategy-lab", label: "Strategy Lab", icon: FlaskConical },
    { to: "/analytics", label: "Analytics", icon: BarChart3 },
  ].filter(item => item.to !== "/analytics" || role === "developer");

  const isActive = (path: string) => {
    if (path === "/") return location.pathname === "/";
    if (path === "/arena") {
      return location.pathname.startsWith("/arena") || location.pathname.startsWith("/negotiate");
    }
    return location.pathname.startsWith(path);
  };

  const apiHealthy = health?.status === "ok";

  return (
    <header className="header-enter sticky top-0 z-30 border-b border-subtle bg-surface/90 backdrop-blur">
      <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-6">
          <Link to="/" className="flex items-center gap-2.5 shrink-0">
            <div className="logo-glow flex h-8 w-8 items-center justify-center rounded-md bg-navy text-xs font-bold tracking-tight text-white">
              A
            </div>
            <div>
              <span className="text-sm font-semibold tracking-tight text-ink">
                ARTHA AI
              </span>
              <p className="text-[11px] text-muted leading-none">
                Negotiation Intelligence
              </p>
            </div>
          </Link>

          <nav className="hidden lg:flex items-center gap-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = isActive(item.to);
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  data-active={active}
                  className={`nav-link inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? "bg-accent-soft text-accent"
                      : "text-muted hover:bg-elevated hover:text-ink"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          {account ? (
            <>
              <span className="hidden xl:block text-xs text-muted truncate max-w-32" title={account.username}>
                {role === "developer" ? "Developer" : "Buyer"} · {account.username}
              </span>
              <button type="button" onClick={logout} className="text-xs font-medium text-accent">Sign out</button>
            </>
          ) : (
            <Link to="/login" className="btn-sheen rounded-md bg-navy px-3 py-2 text-xs font-medium text-white">Sign in</Link>
          )}

          <span
            className={`hidden md:inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium ${
              apiHealthy
                ? "border-status-success/25 bg-emerald-50 text-status-success"
                : "border-subtle bg-elevated text-muted"
            }`}
          >
            {apiHealthy ? <i className="ping-dot !h-1.5 !w-1.5" /> : <Activity className="h-3 w-3 blink" />}
            {apiHealthy
              ? `${health?.database_dialect === "postgresql" ? "Postgres" : "SQLite"} Online`
              : "Connecting"}
          </span>

          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            className="lg:hidden rounded-md border border-subtle p-1.5 text-muted hover:bg-elevated hover:text-ink"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="border-t border-subtle bg-surface px-4 py-3 lg:hidden space-y-2">
          <div className="grid grid-cols-2 gap-1.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = isActive(item.to);
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  onClick={() => setMobileOpen(false)}
                  className={`inline-flex items-center gap-2 rounded-md px-3 py-2 text-xs font-medium ${
                    active ? "bg-accent-soft text-accent" : "bg-elevated text-ink"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </Link>
              );
            })}
          </div>
          {account && <p className="text-xs text-muted break-all">{account.username} · {role}</p>}
        </div>
      )}
    </header>
  );
}
