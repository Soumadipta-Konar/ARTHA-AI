import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Cpu,
  Eye,
  FlaskConical,
  GitBranch,
  History,
  Layers,
  Menu,
  MessageSquare,
  Store,
  User,
  X,
} from "lucide-react";
import { useViewerRole } from "../context/RoleContext";
import type { HealthStatus } from "../types/api";

interface NavbarProps {
  health?: HealthStatus | null;
}

export function Navbar({ health }: NavbarProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const { role, account, workspaceView, setWorkspaceView, logout } = useViewerRole();
  const [mobileOpen, setMobileOpen] = useState(false);

  const inDeveloperWorkspace = role === "developer" && workspaceView === "developer";

  const buyerNavItems = [
    { to: "/", label: "Overview", icon: Layers },
    { to: "/marketplace", label: "Marketplace", icon: Store },
    { to: "/arena", label: "Arena", icon: MessageSquare },
    { to: "/graph", label: "Graph", icon: GitBranch },
    { to: "/observatory", label: "Observatory", icon: Cpu },
    { to: "/strategy-lab", label: "Strategy Lab", icon: FlaskConical },
    ...(account ? [{ to: "/history", label: "History", icon: History }] : []),
    ...(account ? [{ to: "/account", label: "Account", icon: User }] : []),
  ];

  const developerNavItems = [
    { to: "/developer", label: "Developer", icon: Layers },
    { to: "/developer/observatory", label: "Observatory", icon: Cpu },
    { to: "/developer/graph", label: "Graph", icon: GitBranch },
    { to: "/developer/strategy-lab", label: "Strategy Lab", icon: FlaskConical },
    { to: "/developer/analytics", label: "Analytics", icon: BarChart3 },
    { to: "/account", label: "Account", icon: User },
  ];

  const navItems = inDeveloperWorkspace ? developerNavItems : buyerNavItems;

  const isActive = (path: string) => {
    if (path === "/") return location.pathname === "/";
    if (path === "/developer") return location.pathname === "/developer";
    if (path === "/arena") {
      return location.pathname.startsWith("/arena") || location.pathname.startsWith("/negotiate");
    }
    return location.pathname.startsWith(path);
  };

  function toggleWorkspace() {
    if (role !== "developer") return;
    if (workspaceView === "developer") {
      setWorkspaceView("buyer");
      navigate("/");
    } else {
      setWorkspaceView("developer");
      navigate("/developer");
    }
  }

  const apiHealthy = health?.status === "ok";

  return (
    <header className="header-enter sticky top-0 z-30 border-b border-subtle bg-surface/90 backdrop-blur">
      <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-6">
          <Link to={inDeveloperWorkspace ? "/developer" : "/"} className="flex items-center gap-2.5 shrink-0">
            <div className="logo-glow flex h-8 w-8 items-center justify-center rounded-md bg-navy text-xs font-bold tracking-tight text-white">
              A
            </div>
            <div>
              <span className="text-sm font-semibold tracking-tight text-ink">
                ARTHA AI
              </span>
              <p className="text-[11px] text-muted leading-none">
                {inDeveloperWorkspace ? "Developer Console" : "Negotiation Marketplace"}
              </p>
            </div>
          </Link>

          <nav className="hidden lg:flex items-center gap-1" aria-label="Main navigation">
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
          {account && role === "developer" && (
            <button
              type="button"
              onClick={toggleWorkspace}
              className="hidden sm:inline-flex items-center gap-1.5 rounded-md border border-subtle bg-elevated px-2.5 py-1.5 text-[11px] font-medium text-ink hover:border-accent"
              title="Switch displayed workspace (does not change backend permissions)"
            >
              <Eye className="h-3.5 w-3.5 text-accent" />
              {inDeveloperWorkspace ? "Buyer Preview" : "Developer Console"}
            </button>
          )}

          {account ? (
            <>
              <span
                className="hidden xl:block text-xs text-muted truncate max-w-40"
                title={account.email || account.username}
              >
                {role === "developer" ? "Developer" : role === "business" ? "Business" : "Buyer"} ·{" "}
                {account.display_name || account.username}
              </span>
              <button
                type="button"
                onClick={logout}
                className="text-xs font-medium text-accent"
              >
                Sign out
              </button>
            </>
          ) : (
            <div className="flex items-center gap-2">
              <Link
                to="/login"
                className="rounded-md border border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-elevated transition-colors"
              >
                Sign in
              </Link>
              <Link
                to="/login?mode=register"
                className="hidden sm:inline-flex btn-sheen rounded-md bg-navy px-3 py-1.5 text-xs font-medium text-white"
              >
                Create account
              </Link>
            </div>
          )}

          <span
            className={`hidden md:inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium ${
              apiHealthy
                ? "border-status-success/25 bg-emerald-50 text-status-success"
                : "border-subtle bg-elevated text-muted"
            }`}
          >
            {apiHealthy ? <i className="ping-dot !h-1.5 !w-1.5" /> : <Activity className="h-3 w-3 blink" />}
            {apiHealthy ? "Online" : "Connecting"}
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
          {account && role === "developer" && (
            <button
              type="button"
              onClick={() => {
                setMobileOpen(false);
                toggleWorkspace();
              }}
              className="w-full rounded-md border border-subtle bg-elevated px-3 py-2 text-xs font-medium text-ink"
            >
              Switch to {inDeveloperWorkspace ? "Buyer Preview" : "Developer Console"}
            </button>
          )}
          {!account && (
            <div className="grid grid-cols-2 gap-2 pt-1 border-t border-subtle">
              <Link
                to="/login"
                onClick={() => setMobileOpen(false)}
                className="inline-flex items-center justify-center rounded-md border border-subtle bg-surface px-3 py-2 text-xs font-medium text-ink"
              >
                Sign in
              </Link>
              <Link
                to="/login?mode=register"
                onClick={() => setMobileOpen(false)}
                className="inline-flex items-center justify-center rounded-md bg-navy px-3 py-2 text-xs font-medium text-white"
              >
                Create account
              </Link>
            </div>
          )}
          {account && (
            <p className="text-xs text-muted break-all">
              {account.display_name || account.username} · {role}
            </p>
          )}
        </div>
      )}
    </header>
  );
}
