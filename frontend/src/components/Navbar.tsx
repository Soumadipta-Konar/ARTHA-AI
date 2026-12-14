import { Link, useLocation } from "react-router-dom";
import { Activity, BarChart3, ShieldCheck, Store } from "lucide-react";

interface NavbarProps {
  apiHealthy?: boolean;
  rlTrained?: boolean;
}

export function Navbar({ apiHealthy, rlTrained }: NavbarProps) {
  const location = useLocation();

  const navItems = [
    { to: "/", label: "Overview", icon: ShieldCheck },
    { to: "/marketplace", label: "Marketplace", icon: Store },
    { to: "/analytics", label: "Analytics", icon: BarChart3 },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-subtle bg-base/90 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent-soft text-accent font-bold">
            BM
          </div>
          <div>
            <span className="text-base font-semibold tracking-tight text-ink">
              BLACK MARKET AI
            </span>
            <p className="text-[11px] text-muted leading-none">
              Autonomous Negotiation Studio
            </p>
          </div>
        </Link>

        <nav className="flex items-center gap-1.5 sm:gap-2">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active =
              item.to === "/"
                ? location.pathname === "/"
                : location.pathname.startsWith(item.to);
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-accent-soft text-accent"
                    : "text-muted hover:bg-surface hover:text-ink"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="hidden sm:flex items-center gap-2 text-xs">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
              apiHealthy
                ? "border-status-success/30 bg-status-success/10 text-status-success"
                : "border-subtle bg-surface text-muted"
            }`}
          >
            <Activity className="h-3.5 w-3.5" />
            {apiHealthy ? "API Online" : "Connecting"}
          </span>
          {rlTrained && (
            <span className="rounded-full border border-accent/30 bg-accent-soft px-2.5 py-1 text-accent">
              RL Policy Active
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
