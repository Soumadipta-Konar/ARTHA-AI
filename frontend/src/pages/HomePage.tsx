import { useEffect, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, FileCheck2, ShieldCheck, Store } from "lucide-react";
import { fetchHealth } from "../api/client";
import { MetricTile, Panel, StatusBadge } from "../components/ui";
import { NetworkBackdrop } from "../components/NetworkBackdrop";
import { Reveal } from "../animations/motion";
import { useViewerRole } from "../context/RoleContext";
import type { HealthStatus } from "../types/api";

export function HomePage() {
  const { account, role, workspaceView } = useViewerRole();
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => setHealth(null));
  }, []);

  const showDevShortcut = account && role === "developer" && workspaceView === "developer";

  const highlights = [
    {
      title: "Transparent Product Catalog",
      description:
        "Browse verified hardware listings, compare technical specifications side by side, and review current availability.",
      icon: Store,
      to: "/marketplace",
      cta: "Browse Marketplace",
    },
    {
      title: "Direct Price Negotiation",
      description:
        "Submit offers and technical questions in real time with grounded product answers and clear counteroffers.",
      icon: FileCheck2,
      to: "/arena",
      cta: "Open Negotiation Arena",
    },
    {
      title: "Private Personal History",
      description:
        "Your conversations, offers, and transaction outcomes are securely scoped to your own account.",
      icon: ShieldCheck,
      to: account ? "/history" : "/login",
      cta: account ? "View My History" : "Sign in to Start",
    },
  ];

  return (
    <div className="mx-auto max-w-[1440px] px-4 py-8 sm:px-6 space-y-6">
      <Panel className="relative overflow-hidden p-6 sm:p-10">
        <NetworkBackdrop className="opacity-70" />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-white via-white/75 to-transparent" />
        <div className="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-8 space-y-4">
            <StatusBadge tone="blue">ARTHA AI · Marketplace Negotiation</StatusBadge>
            <h1 className="text-2xl sm:text-4xl font-semibold tracking-tight text-ink leading-tight">
              <span className="sr-only">Every Offer Is a Move. Every Deal Is a Strategy.</span>
              {"Every Offer Is a Move.".split(" ").map((w, i) => (
                <span key={w + i} aria-hidden className="word-in mr-[0.25em]" style={{ "--i": i } as CSSProperties}>{w}</span>
              ))}
              <br className="hidden sm:block" />
              {"Every Deal Is a Strategy.".split(" ").map((w, i) => (
                <span key={w + i} aria-hidden className="word-in text-flow mr-[0.25em]" style={{ "--i": i + 5 } as CSSProperties}>{w}</span>
              ))}
            </h1>
            <p className="max-w-2xl text-sm sm:text-base text-muted leading-relaxed">
              Explore verified hardware listings, ask detailed specification and warranty questions,
              and negotiate pricing privately in your personal arena.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                to="/marketplace"
                className="btn-sheen inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover transition-colors"
              >
                Start Negotiation
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/arena"
                className="inline-flex items-center gap-2 rounded-md border border-subtle bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-elevated transition-colors"
              >
                Open Negotiation Arena
              </Link>
              {showDevShortcut && (
                <Link
                  to="/developer"
                  className="inline-flex items-center gap-1.5 rounded-md border border-accent/30 bg-accent-soft px-3 py-2 text-sm font-medium text-accent"
                >
                  Open Developer Console
                </Link>
              )}
            </div>
          </div>

          <div className="lg:col-span-4 float-y rounded-md border border-subtle bg-elevated/85 p-4 space-y-3 backdrop-blur">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-ink">Marketplace Status</span>
              <StatusBadge tone={health?.status === "ok" ? "success" : "neutral"}>
                <i className={health?.status === "ok" ? "ping-dot !h-1.5 !w-1.5" : "ping-dot !h-1.5 !w-1.5 blink"} />
                {health?.status === "ok" ? "Available" : "Checking"}
              </StatusBadge>
            </div>
            <dl className="space-y-2 text-xs">
              <div className="flex items-center justify-between border-b border-subtle pb-1.5">
                <dt className="text-muted">Active Listings</dt>
                <dd className="font-numeric font-medium text-ink">{health?.products_count ?? "—"}</dd>
              </div>
              <div className="flex items-center justify-between border-b border-subtle pb-1.5">
                <dt className="text-muted">Account Privacy</dt>
                <dd className="font-medium text-ink inline-flex items-center gap-1">
                  <CheckCircle2 className="h-3.5 w-3.5 text-status-success" /> Private Sessions
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted">Sign-in</dt>
                <dd className="font-medium text-ink">{account ? "Signed in" : "Guest"}</dd>
              </div>
            </dl>
          </div>
        </div>
      </Panel>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <MetricTile
          label="Catalog Products"
          value={health?.products_count ?? "—"}
          hint="Available hardware listings"
        />
        <MetricTile
          label="Session Isolation"
          value="Private"
          hint="Only you can view your negotiations and outcomes"
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {highlights.map((cap, idx) => {
          const Icon = cap.icon;
          return (
            <Reveal key={cap.title} delay={idx * 100} className="h-full">
              <Panel interactive className="group h-full p-5 flex flex-col justify-between space-y-4">
                <div className="space-y-2.5">
                  <div className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-subtle bg-elevated text-navy transition-all duration-300 group-hover:border-accent group-hover:bg-accent-soft group-hover:text-accent">
                    <Icon className="h-4 w-4" />
                  </div>
                  <h2 className="text-base font-semibold text-ink">{cap.title}</h2>
                  <p className="text-xs sm:text-sm text-muted leading-relaxed">
                    {cap.description}
                  </p>
                </div>
                <Link
                  to={cap.to}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-accent hover:text-accent-hover"
                >
                  {cap.cta}
                  <ArrowRight className="h-3.5 w-3.5 transition-transform duration-300 group-hover:translate-x-1.5" />
                </Link>
              </Panel>
            </Reveal>
          );
        })}
      </div>
    </div>
  );
}
