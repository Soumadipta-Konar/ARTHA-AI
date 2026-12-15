import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  BarChart3,
  CheckCircle2,
  FileSearch,
  Lock,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { fetchSessionAnalytics, fetchSessionTrace } from "../api/client";
import { formatCurrency, MetricTile, Panel, StatusBadge } from "../components/ui";
import { useViewerRole } from "../context/RoleContext";
import type { NegotiationAnalytics, RoleFilteredTraceResponse } from "../types/api";

export function ResultsPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const { role } = useViewerRole();

  const [analytics, setAnalytics] = useState<NegotiationAnalytics | null>(null);
  const [traceData, setTraceData] = useState<RoleFilteredTraceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sessionId) return;
    setLoading(true);
    Promise.all([
      fetchSessionAnalytics(sessionId),
      fetchSessionTrace(sessionId, role).catch(() => null),
    ])
      .then(([data, tr]) => {
        setAnalytics(data);
        setTraceData(tr);
        setError(null);
      })
      .catch(() => setError("Unable to load session debrief."))
      .finally(() => setLoading(false));
  }, [sessionId, role]);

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
        <p className="text-sm text-status-danger">{error || "Results unavailable."}</p>
        <Link to="/marketplace" className="text-sm text-accent hover:underline">
          Back to Marketplace
        </Link>
      </div>
    );
  }

  const accepted = analytics.status === "ACCEPTED";
  const savings =
    accepted && analytics.agreed_price !== null
      ? Math.max(0, analytics.initial_asking_price - analytics.agreed_price)
      : 0;
  const trace = analytics.last_decision_trace || {};
  const devTrace = traceData?.decision_trace || trace;

  const lessons: string[] = [];
  if (accepted) {
    lessons.push(
      `Closed deal after ${analytics.current_round} round(s) with ${formatCurrency(savings)} movement below list price.`
    );
  } else if (analytics.status === "FAILED") {
    lessons.push(
      "Reached round/floor boundary without agreement; seller reservation floor remained strictly protected."
    );
  } else {
    lessons.push("Session is still ACTIVE; return to Arena to submit final buyer moves.");
  }
  if (analytics.retrieved_documents.length > 0) {
    lessons.push(
      `Grounded responses using ${analytics.retrieved_documents.length} verified Hybrid RAG source excerpt(s).`
    );
  }
  if (trace.was_overridden) {
    lessons.push("Deterministic DecisionValidator intervened to prevent policy or floor violation.");
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 space-y-5">
      <Panel className="p-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          {accepted ? (
            <CheckCircle2 className="h-7 w-7 text-status-success shrink-0" />
          ) : (
            <XCircle className="h-7 w-7 text-status-danger shrink-0" />
          )}
          <div>
            <h1 className="text-xl font-semibold text-ink">
              {accepted
                ? "Negotiation Completed — Deal Closed"
                : analytics.status === "FAILED"
                ? "Negotiation Closed — No Agreement"
                : "Negotiation In Progress — Live Debrief"}
            </h1>
            <p className="text-xs sm:text-sm text-muted">
              {analytics.product_name} ({analytics.product_sku}) · Strategy:{" "}
              <span className="font-medium text-ink">{analytics.active_strategy}</span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Link
            to={`/negotiate/${analytics.session_id}`}
            className="rounded-md border border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-elevated"
          >
            Back to Arena
          </Link>
          <Link
            to={`/analytics/${analytics.session_id}`}
            className="inline-flex items-center gap-1.5 rounded-md bg-navy px-3.5 py-1.5 text-xs font-medium text-white"
          >
            <BarChart3 className="h-3.5 w-3.5" /> Progression Chart
          </Link>
        </div>
      </Panel>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <MetricTile label="Initial Ask" value={formatCurrency(analytics.initial_asking_price)} />
        <MetricTile
          label={accepted ? "Agreed Deal Price" : "Final Seller Quote"}
          value={formatCurrency(analytics.agreed_price ?? analytics.final_or_current_price)}
        />
        <MetricTile
          label="Discount Achieved"
          value={formatCurrency(savings)}
          hint={
            analytics.initial_asking_price > 0
              ? `${((savings / analytics.initial_asking_price) * 100).toFixed(1)}% off initial ask`
              : undefined
          }
        />
        <MetricTile
          label="Rounds Played"
          value={`${analytics.current_round} / ${analytics.max_rounds}`}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Panel className="p-5 space-y-3 text-xs">
          <div className="flex items-center justify-between border-b border-subtle pb-2">
            <span className="font-semibold text-ink inline-flex items-center gap-1.5">
              {role === "buyer" ? (
                <Lock className="h-4 w-4 text-navy" />
              ) : (
                <ShieldCheck className="h-4 w-4 text-accent" />
              )}
              {role === "developer" ? "Developer Strategy & Model Audit" : "Deal & Guardrail Summary"}
            </span>
            <StatusBadge tone={trace.was_overridden ? "warning" : "success"}>
              {trace.was_overridden ? "Guardrail Clamped" : "Policy Validated"}
            </StatusBadge>
          </div>

          <p className="text-muted leading-relaxed">
            {String(trace.rationale || "Deterministic margin boundaries enforced across all turns.")}
          </p>

          {role === "developer" ? (
            <dl className="grid grid-cols-2 gap-2.5 pt-1">
              <div className="rounded border border-subtle bg-elevated p-2.5">
                <dt className="text-muted">Validated Action</dt>
                <dd className="font-numeric font-semibold text-ink">
                  {String(devTrace.validated_action || "—")}
                </dd>
              </div>
              <div className="rounded border border-subtle bg-elevated p-2.5">
                <dt className="text-muted">LLM Provider / Model</dt>
                <dd className="font-numeric text-ink">
                  {String(devTrace.llm_provider || "fallback")} ({String(devTrace.llm_model || "template")})
                </dd>
              </div>
              <div className="rounded border border-subtle bg-elevated p-2.5">
                <dt className="text-muted">Nash Bargaining Ref</dt>
                <dd className="font-numeric font-semibold text-ink">
                  {devTrace.game_theory?.nash_price
                    ? formatCurrency(Number(devTrace.game_theory.nash_price))
                    : "n/a"}
                </dd>
              </div>
              <div className="rounded border border-subtle bg-elevated p-2.5">
                <dt className="text-muted">RL Policy Used</dt>
                <dd className="font-numeric font-semibold text-ink">
                  {devTrace.rl_inference?.rl_used ? "Yes" : "Fallback / Advisory"}
                </dd>
              </div>
            </dl>
          ) : (
            <div className="rounded border border-subtle bg-elevated p-3 text-muted">
              Buyer View displays verified outcomes and cited specifications while protecting internal pricing constraints.
            </div>
          )}

          <div className="pt-2 border-t border-subtle space-y-1">
            <p className="font-semibold text-ink">Negotiation Takeaways</p>
            <ul className="list-disc list-inside space-y-1 text-muted">
              {lessons.map((l, idx) => (
                <li key={idx}>{l}</li>
              ))}
            </ul>
          </div>
        </Panel>

        <Panel className="p-5 space-y-3 text-xs">
          <div className="flex items-center gap-1.5 border-b border-subtle pb-2 font-semibold text-ink">
            <FileSearch className="h-4 w-4 text-accent" />
            <span>Evidence Cited During Negotiation ({analytics.retrieved_documents.length})</span>
          </div>

          {analytics.retrieved_documents.length === 0 ? (
            <p className="text-muted">No RAG technical chunks were cited in this session.</p>
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
              {analytics.retrieved_documents.map((doc, idx) => (
                <div key={idx} className="rounded border border-subtle bg-elevated p-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-ink">
                      {doc.doc_key || doc.title || "Knowledge Document"}
                    </span>
                    {doc.rrf_score !== undefined && doc.rrf_score !== null && (
                      <span className="font-numeric text-[11px] text-accent">
                        RRF {Number(doc.rrf_score).toFixed(4)}
                      </span>
                    )}
                  </div>
                  <p className="text-muted leading-relaxed">
                    {doc.excerpt || `Section: ${doc.section || "General"}`}
                  </p>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
