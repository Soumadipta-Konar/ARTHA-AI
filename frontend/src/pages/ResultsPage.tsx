import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { BarChart3, CheckCircle2, FileSearch, ShieldAlert, XCircle } from "lucide-react";
import { fetchSessionAnalytics } from "../api/client";
import type { NegotiationAnalytics } from "../types/api";

export function ResultsPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const [analytics, setAnalytics] = useState<NegotiationAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sessionId) return;
    fetchSessionAnalytics(sessionId)
      .then((data) => {
        setAnalytics(data);
        setError(null);
      })
      .catch(() => setError("Unable to load session results."))
      .finally(() => setLoading(false));
  }, [sessionId]);

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10">
        <div className="h-72 animate-pulse rounded-card border border-subtle bg-surface" />
      </div>
    );
  }

  if (error || !analytics) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10 space-y-3">
        <p className="text-status-danger">{error || "Results unavailable."}</p>
        <Link to="/marketplace" className="text-sm text-accent hover:underline">
          Back to Marketplace
        </Link>
      </div>
    );
  }

  const accepted = analytics.status === "ACCEPTED";
  const savings = accepted && analytics.agreed_price !== null
    ? Math.max(0, analytics.initial_asking_price - analytics.agreed_price)
    : 0;
  const trace = analytics.last_decision_trace || {};
  const buyerAnalysis = trace.buyer_analysis || {};
  const gt = trace.game_theory || {};
  const rl = trace.rl_inference || {};

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 space-y-6">
      {/* Outcome Header */}
      <section className="rounded-card border border-subtle bg-surface p-6 sm:p-8 shadow-card">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            {accepted ? (
              <CheckCircle2 className="h-8 w-8 text-status-success shrink-0 mt-0.5" />
            ) : (
              <XCircle className="h-8 w-8 text-status-danger shrink-0 mt-0.5" />
            )}
            <div>
              <p className="text-xs font-mono text-accent-secondary">{analytics.product_sku}</p>
              <h1 className="text-2xl font-bold text-ink">
                {accepted ? "Negotiation Completed — Deal Closed" : `Session Status: ${analytics.status}`}
              </h1>
              <p className="text-sm text-muted">{analytics.product_name}</p>
            </div>
          </div>

          <div className="flex gap-2">
            <Link
              to={`/analytics/${analytics.session_id}`}
              className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white hover:opacity-90"
            >
              <BarChart3 className="h-4 w-4" />
              Detailed Charts
            </Link>
            <Link
              to="/marketplace"
              className="rounded-lg border border-subtle bg-elevated px-4 py-2 text-sm font-medium text-ink hover:border-accent/50"
            >
              New Session
            </Link>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div className="rounded-lg bg-elevated p-4">
            <p className="text-xs text-muted">Initial Ask</p>
            <p className="mt-1 text-lg font-bold text-ink">
              ${analytics.initial_asking_price.toLocaleString()}
            </p>
          </div>
          <div className="rounded-lg bg-elevated p-4">
            <p className="text-xs text-muted">Final / Agreed Price</p>
            <p className="mt-1 text-lg font-bold text-accent-secondary">
              ${(analytics.agreed_price ?? analytics.final_or_current_price).toLocaleString()}
            </p>
          </div>
          <div className="rounded-lg bg-elevated p-4">
            <p className="text-xs text-muted">Buyer Discount Achieved</p>
            <p className="mt-1 text-lg font-bold text-status-success">
              ${savings.toLocaleString()}
            </p>
          </div>
          <div className="rounded-lg bg-elevated p-4">
            <p className="text-xs text-muted">Rounds Used</p>
            <p className="mt-1 text-lg font-bold text-ink">
              {analytics.current_round} / {analytics.max_rounds}
            </p>
          </div>
        </div>
      </section>

      {/* Post-Game Explainability (XAI): Decision Rationale */}
      <section className="rounded-card border border-subtle bg-surface p-6 shadow-card space-y-4">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-5 w-5 text-accent" />
          <h2 className="text-lg font-semibold text-ink">
            Post-Game Decision Explainability (XAI)
          </h2>
        </div>

        <div className="rounded-lg border border-subtle bg-elevated p-4 space-y-2 text-sm">
          <p className="text-ink">
            <span className="text-muted">Selected Action: </span>
            <span className="font-semibold">{trace.validated_action || "—"}</span>
            {trace.was_overridden && (
              <span className="ml-2 rounded bg-status-warning/15 px-2 py-0.5 text-xs text-status-warning">
                Guardrail Override Applied
              </span>
            )}
          </p>
          <p className="text-muted">
            <span className="text-ink font-medium">Rationale: </span>
            {trace.rationale || "Standard strategic decision trace."}
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-3 text-xs">
          <div className="rounded-lg bg-elevated p-4 space-y-1.5">
            <p className="font-semibold text-ink uppercase tracking-wider">Buyer Behavior Model</p>
            <p className="text-muted">
              Est. WTP: <span className="text-ink font-medium">${analytics.est_buyer_wtp?.toLocaleString() ?? "—"}</span>
            </p>
            <p className="text-muted">
              Desperation: <span className="text-ink font-medium">{(analytics.est_buyer_desperation * 100).toFixed(0)}%</span>
            </p>
            <p className="text-muted">
              Patterns: <span className="text-ink">{(buyerAnalysis.pattern_tags || []).join(", ") || "standard"}</span>
            </p>
          </div>

          <div className="rounded-lg bg-elevated p-4 space-y-1.5">
            <p className="font-semibold text-ink uppercase tracking-wider">Game Theory Equilibrium</p>
            <p className="text-muted">
              Nash Bargaining Price: <span className="text-ink font-medium">${gt.nash_price?.toLocaleString() ?? "—"}</span>
            </p>
            <p className="text-muted">
              Bargaining Power (β): <span className="text-ink font-medium">{gt.bargaining_power ?? "—"}</span>
            </p>
            <p className="text-muted">
              Est. Failure Risk: <span className="text-ink font-medium">{gt.failure_probability !== undefined ? `${(gt.failure_probability * 100).toFixed(1)}%` : "—"}</span>
            </p>
          </div>

          <div className="rounded-lg bg-elevated p-4 space-y-1.5">
            <p className="font-semibold text-ink uppercase tracking-wider">RL Policy Inference</p>
            <p className="text-muted">
              Q-Policy Trained: <span className="text-ink font-medium">{rl.policy_trained ? "Yes" : "No"}</span>
            </p>
            <p className="text-muted">
              RL Policy Used: <span className="text-ink font-medium">{rl.rl_used ? "Yes" : "Fallback"}</span>
            </p>
            <p className="text-muted font-mono truncate">
              State: <span className="text-ink">{rl.state_key || "—"}</span>
            </p>
          </div>
        </div>
      </section>

      {/* Retrieved Hybrid RAG Documents */}
      <section className="rounded-card border border-subtle bg-surface p-6 shadow-card space-y-4">
        <div className="flex items-center gap-2">
          <FileSearch className="h-5 w-5 text-accent-secondary" />
          <h2 className="text-lg font-semibold text-ink">
            Retrieved Hybrid RAG Knowledge Sources ({analytics.retrieved_documents.length})
          </h2>
        </div>

        {analytics.retrieved_documents.length === 0 ? (
          <p className="text-sm text-muted">
            No knowledge chunks were retrieved during this session (run RAG ingestion to populate index).
          </p>
        ) : (
          <div className="space-y-3">
            {analytics.retrieved_documents.map((doc, idx) => (
              <div key={idx} className="rounded-lg border border-subtle bg-elevated p-4 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm font-semibold text-ink">
                    {doc.title || doc.doc_key} — <span className="text-accent-secondary">{doc.section}</span>
                  </div>
                  <div className="flex flex-wrap gap-2 text-[11px] font-mono text-muted">
                    {doc.rrf_score !== undefined && doc.rrf_score !== null && (
                      <span>RRF: {doc.rrf_score.toFixed(4)}</span>
                    )}
                    {doc.dense_score !== undefined && doc.dense_score !== null && (
                      <span>Dense: {doc.dense_score.toFixed(3)}</span>
                    )}
                    {doc.sparse_score !== undefined && doc.sparse_score !== null && (
                      <span>BM25: {doc.sparse_score.toFixed(2)}</span>
                    )}
                    {doc.rerank_score !== undefined && doc.rerank_score !== null && (
                      <span>Rerank: {doc.rerank_score.toFixed(2)}</span>
                    )}
                  </div>
                </div>
                {doc.excerpt && <p className="text-xs text-muted leading-relaxed">{doc.excerpt}</p>}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
