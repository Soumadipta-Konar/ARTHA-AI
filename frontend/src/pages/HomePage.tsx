import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, BrainCircuit, Database, Scale, Sparkles } from "lucide-react";
import { fetchHealth } from "../api/client";
import type { HealthStatus } from "../types/api";

export function HomePage() {
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const pillars = [
    {
      title: "Hybrid RAG Grounding",
      description:
        "Dense vector cosine similarity + BM25/FTS lexical retrieval fused via Reciprocal Rank Fusion (RRF) and Cross-Encoder reranking.",
      icon: Database,
    },
    {
      title: "Game Theory Engine",
      description:
        "Asymmetric Nash Bargaining, time-discounted buyer/seller utility, sequential concession curves, and failure-risk payoffs.",
      icon: Scale,
    },
    {
      title: "Reinforcement Learning",
      description:
        "Offline-trained tabular Q-learning across simulated buyer personalities, strictly validated above reservation margins.",
      icon: BrainCircuit,
    },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 space-y-12">
      <section className="rounded-card border border-subtle bg-surface p-8 sm:p-12 shadow-card">
        <div className="max-w-3xl space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-accent/30 bg-accent-soft px-3 py-1 text-xs font-medium text-accent">
            <Sparkles className="h-3.5 w-3.5" />
            Multi-Agent Strategic Negotiation Platform
          </div>
          <h1 className="text-3xl sm:text-5xl font-bold tracking-tight text-ink">
            Negotiate against an autonomous AI seller powered by Game Theory, RL & Hybrid RAG.
          </h1>
          <p className="text-base sm:text-lg text-muted leading-relaxed">
            Test your bargaining tactics across specialized hardware assets. Every offer is evaluated
            for willingness to pay, market scarcity, Nash equilibrium targets, and grounded product
            specifications—while hard pricing guardrails protect seller margins.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              to="/marketplace"
              className="inline-flex items-center gap-2 rounded-lg bg-accent px-5 py-2.5 text-sm font-semibold text-white transition hover:opacity-90"
            >
              Browse Marketplace
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/analytics"
              className="inline-flex items-center gap-2 rounded-lg border border-subtle bg-elevated px-5 py-2.5 text-sm font-semibold text-ink transition hover:border-accent/50"
            >
              View Performance Analytics
            </Link>
          </div>
        </div>
      </section>

      <section className="grid gap-6 md:grid-cols-3">
        {pillars.map((pillar) => {
          const Icon = pillar.icon;
          return (
            <div
              key={pillar.title}
              className="rounded-card border border-subtle bg-surface p-6 shadow-card space-y-3"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-accent-soft text-accent">
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="text-lg font-semibold text-ink">{pillar.title}</h2>
              <p className="text-sm text-muted leading-relaxed">{pillar.description}</p>
            </div>
          );
        })}
      </section>

      {health && (
        <section className="rounded-card border border-subtle bg-surface p-6 shadow-card">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-muted mb-4">
            Live System Readiness
          </h3>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="rounded-lg bg-elevated p-4">
              <p className="text-xs text-muted">Catalog Items</p>
              <p className="mt-1 text-2xl font-bold text-ink">{health.products_count}</p>
            </div>
            <div className="rounded-lg bg-elevated p-4">
              <p className="text-xs text-muted">Indexed RAG Chunks</p>
              <p className="mt-1 text-2xl font-bold text-ink">{health.rag_chunks_count}</p>
            </div>
            <div className="rounded-lg bg-elevated p-4">
              <p className="text-xs text-muted">RL Q-Policy</p>
              <p className="mt-1 text-lg font-semibold text-status-success">
                {health.rl_policy_trained ? "Trained" : "Fallback"}
              </p>
            </div>
            <div className="rounded-lg bg-elevated p-4">
              <p className="text-xs text-muted">Database Engine</p>
              <p className="mt-1 text-lg font-semibold text-accent-secondary uppercase">
                {health.database_dialect}
              </p>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
