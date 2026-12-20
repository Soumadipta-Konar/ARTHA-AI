import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BrainCircuit,
  Cpu,
  Database,
  FlaskConical,
  GitBranch,
  Scale,
  ShieldCheck,
} from "lucide-react";
import { fetchHealth, fetchPlatformAnalytics } from "../api/client";
import { formatCurrency, MetricTile, Panel, StatusBadge } from "../components/ui";
import type { HealthStatus, PlatformAnalytics } from "../types/api";

import { useViewerRole } from "../context/RoleContext";

export function HomePage() {
  const { role } = useViewerRole();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [analytics, setAnalytics] = useState<PlatformAnalytics | null>(null);

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => setHealth(null));
    if (role === "developer") fetchPlatformAnalytics().then(setAnalytics).catch(() => setAnalytics(null));
  }, [role]);

  const capabilities = [
    {
      title: "Hybrid GraphRAG Grounding",
      description:
        "Dense vector cosine similarity, BM25/FTS lexical fusion, Cross-Encoder reranking, and Neo4j Knowledge Graph multi-hop verification.",
      icon: Database,
      to: "/graph",
      cta: "Explore Knowledge Graph",
    },
    {
      title: "Game Theory & RL Decision Core",
      description:
        "Asymmetric Nash Bargaining ZOPA analysis combined with offline-trained Q-learning and adaptive concession & refusal heuristics.",
      icon: Scale,
      to: "/strategy-lab",
      cta: "Open Strategy Lab",
    },
    {
      title: "Bounded Multi-Agent Guardrails",
      description:
        "Conditional LangGraph supervisor with deterministic floor-price locking and structured LLM price audit before every turn.",
      icon: ShieldCheck,
      to: "/observatory",
      cta: "Inspect Observatory",
    },
  ];

  const dbLabel =
    health?.database_dialect === "postgresql"
      ? "PostgreSQL + pgvector"
      : health?.database_dialect || "Connecting";

  const graphLabel = health?.neo4j_connected
    ? "Neo4j AuraDB (Live)"
    : health?.graph_backend || "Local Snapshot";

  return (
    <div className="mx-auto max-w-[1440px] px-4 py-8 sm:px-6 space-y-6">
      <Panel className="p-6 sm:p-10">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-8 space-y-4">
            <StatusBadge tone="blue">ARTHA AI · Enterprise Negotiation Intelligence</StatusBadge>
            <h1 className="text-2xl sm:text-4xl font-semibold tracking-tight text-ink leading-tight">
              Every Offer Is a Move. Every Deal Is a Strategy.
            </h1>
            <p className="max-w-2xl text-sm sm:text-base text-muted leading-relaxed">
              ARTHA AI combines conditional LangGraph agent orchestration, Hybrid GraphRAG
              technical verification, and Game Theory + RL pricing bound by deterministic
              financial guardrails.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                to="/marketplace"
                className="inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover transition-colors"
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
              <Link
                to="/strategy-lab"
                className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-medium text-muted hover:text-ink"
              >
                <FlaskConical className="h-4 w-4" />
                Run Strategy Benchmark
              </Link>
            </div>
          </div>

          <div className="lg:col-span-4 rounded-md border border-subtle bg-elevated p-4 space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-ink">System Readiness (Live)</span>
              <StatusBadge tone={health?.status === "ok" ? "success" : "neutral"}>
                {health?.status === "ok" ? "Healthy" : "Checking"}
              </StatusBadge>
            </div>
            <dl className="space-y-2 text-xs">
              <div className="flex items-center justify-between border-b border-subtle pb-1.5">
                <dt className="text-muted">Database</dt>
                <dd className="font-numeric font-medium text-ink">{dbLabel}</dd>
              </div>
              <div className="flex items-center justify-between border-b border-subtle pb-1.5">
                <dt className="text-muted">Knowledge Graph</dt>
                <dd className="font-numeric font-medium text-ink">{graphLabel}</dd>
              </div>
              <div className="flex items-center justify-between border-b border-subtle pb-1.5">
                <dt className="text-muted">RL Policy</dt>
                <dd className="font-numeric font-medium text-ink">
                  {health?.rl_policy_trained ? "Trained" : "Untrained"}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted">Query LLM Providers</dt>
                <dd className="font-numeric font-medium text-ink">
                  {health?.active_llm_providers?.length
                    ? health.active_llm_providers.join(" → ")
                    : "Deterministic fallback"}
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </Panel>

      <div className={`grid grid-cols-2 gap-4 ${analytics ? "lg:grid-cols-4" : ""}`}>
        <MetricTile
          label="Catalog Products"
          value={health?.products_count ?? "—"}
          hint="Active seller-configured SKUs"
        />
        <MetricTile
          label="Indexed RAG Chunks"
          value={health?.rag_chunks_count ?? "—"}
          hint="pgvector + BM25/FTS chunks"
        />
        {analytics && <>
        <MetricTile
          label="Recorded Sessions"
          value={analytics?.total_sessions ?? 0}
          hint={
            analytics && analytics.total_sessions > 0
              ? `${Math.round(analytics.transaction_success_rate * 100)}% agreement rate`
              : "No live sessions run yet"
          }
        />
        <MetricTile
          label="Avg Deal Price"
          value={
            analytics && analytics.avg_selling_price > 0
              ? formatCurrency(analytics.avg_selling_price)
              : "—"
          }
          hint="Computed strictly from accepted sessions"
        />
        </>}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {capabilities.map((cap) => {
          const Icon = cap.icon;
          return (
            <Panel key={cap.title} className="p-5 flex flex-col justify-between space-y-4">
              <div className="space-y-2.5">
                <div className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-subtle bg-elevated text-navy">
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
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Panel>
          );
        })}
      </div>

      <Panel className="p-5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-4 border-b border-subtle">
          <div>
            <h2 className="text-sm font-semibold text-ink">How the Intelligence Pipeline Operates</h2>
            <p className="text-xs text-muted">
              Each buyer message flows through deterministic pricing guardrails and verifiable evidence retrieval.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-muted">
            <Cpu className="h-3.5 w-3.5 text-accent" />
            <span>{role === "developer" ? "Developer access · Analytics and execution traces" : "Sign in to start or resume your negotiations."}</span>
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 pt-4 text-xs">
          <div className="space-y-1">
            <p className="font-numeric text-[11px] font-semibold text-accent">01 · INTENT & MEMORY</p>
            <p className="font-medium text-ink">Classify intent & load facts</p>
            <p className="text-muted">Separates verified session facts from behavioral hypotheses with injection filtering.</p>
          </div>
          <div className="space-y-1">
            <p className="font-numeric text-[11px] font-semibold text-accent">02 · HYBRID GRAPHRAG</p>
            <p className="font-medium text-ink">Retrieve & verify evidence</p>
            <p className="text-muted">RRF vector + keyword retrieval paired with Neo4j multi-hop product/warranty facts.</p>
          </div>
          <div className="space-y-1">
            <p className="font-numeric text-[11px] font-semibold text-accent">03 · STRATEGY ENGINE</p>
            <p className="font-medium text-ink">Score Nash ZOPA & RL action</p>
            <p className="text-muted">Game Theory + Q-learning propose concession curves clamped strictly above seller floor.</p>
          </div>
          <div className="space-y-1">
            <p className="font-numeric text-[11px] font-semibold text-accent">04 · AUDIT & DEBRIEF</p>
            <p className="font-medium text-ink">Lock price & verify reply</p>
            <p className="text-muted">Structured price verification rejects unauthorized LLM discounts automatically.</p>
          </div>
        </div>
        <div className="mt-4 pt-3 border-t border-subtle flex flex-wrap gap-3 text-xs">
          <Link to="/graph" className="inline-flex items-center gap-1 text-muted hover:text-ink">
            <GitBranch className="h-3.5 w-3.5" /> Knowledge Graph Explorer
          </Link>
          <Link to="/observatory" className="inline-flex items-center gap-1 text-muted hover:text-ink">
            <BrainCircuit className="h-3.5 w-3.5" /> Agent Observatory
          </Link>
          {role === "developer" && <Link to="/analytics" className="inline-flex items-center gap-1 text-muted hover:text-ink">
            History & Analytics
          </Link>}
        </div>
      </Panel>
    </div>
  );
}
