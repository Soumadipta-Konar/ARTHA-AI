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
import {
  fetchSession,
  fetchSessionAnalytics,
  fetchSessionHistory,
  fetchSessionTrace,
} from "../api/client";
import { formatCurrency, MetricTile, Panel, StatusBadge } from "../components/ui";
import { useViewerRole } from "../context/RoleContext";
import type {
  NegotiationAnalytics,
  NegotiationSession,
  OfferHistoryItem,
  RetrievedDocRef,
  RoleFilteredTraceResponse,
} from "../types/api";

interface ResultsPageProps {
  forceDeveloperView?: boolean;
}

export function ResultsPage({ forceDeveloperView = false }: ResultsPageProps) {
  const { sessionId } = useParams<{ sessionId: string }>();
  const { role, workspaceView } = useViewerRole();
  const isDeveloperView =
    role === "developer" && (forceDeveloperView || workspaceView === "developer");

  const [analytics, setAnalytics] = useState<NegotiationAnalytics | null>(null);
  const [traceData, setTraceData] = useState<RoleFilteredTraceResponse | null>(null);
  const [buyerSession, setBuyerSession] = useState<NegotiationSession | null>(null);
  const [buyerOffers, setBuyerOffers] = useState<OfferHistoryItem[]>([]);
  const [buyerDocs, setBuyerDocs] = useState<RetrievedDocRef[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sessionId) return;
    setLoading(true);
    if (isDeveloperView) {
      Promise.all([
        fetchSessionAnalytics(sessionId),
        fetchSessionTrace(sessionId, "developer").catch(() => null),
      ])
        .then(([data, tr]) => {
          setAnalytics(data);
          setTraceData(tr);
          setError(null);
        })
        .catch(() => setError("Unable to load session debrief."))
        .finally(() => setLoading(false));
    } else {
      // Strictly buyer-safe endpoints (never calls developer-only /analytics).
      Promise.all([
        fetchSession(sessionId),
        fetchSessionHistory(sessionId),
        fetchSessionTrace(sessionId, "buyer").catch(() => null),
      ])
        .then(([sess, hist, tr]) => {
          setBuyerSession(sess);
          setBuyerOffers(hist.offers || []);
          setBuyerDocs(tr?.retrieved_doc_refs || []);
          setError(null);
        })
        .catch(() => setError("Unable to load transaction outcome."))
        .finally(() => setLoading(false));
    }
  }, [sessionId, isDeveloperView]);

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10">
        <div className="h-72 animate-pulse rounded-card border border-subtle bg-surface" />
      </div>
    );
  }

  if (!isDeveloperView) {
    if (error || !buyerSession) {
      return (
        <div className="mx-auto max-w-5xl px-4 py-10 space-y-3">
          <p className="text-sm text-status-danger">{error || "Outcome unavailable."}</p>
          <Link to="/history" className="text-sm text-accent hover:underline">
            Back to My Negotiations
          </Link>
        </div>
      );
    }

    const accepted = buyerSession.status === "ACCEPTED";
    const savings =
      accepted && buyerSession.agreed_price !== null
        ? Math.max(0, buyerSession.initial_asking_price - buyerSession.agreed_price)
        : 0;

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
                  ? "Transaction Outcome — Deal Closed"
                  : buyerSession.status === "FAILED"
                  ? "Transaction Outcome — No Agreement"
                  : "Negotiation In Progress"}
              </h1>
              <p className="text-xs sm:text-sm text-muted">
                {buyerSession.product_name} ({buyerSession.product_sku})
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Link
              to={`/negotiate/${buyerSession.session_id}`}
              className="rounded-md border border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-elevated"
            >
              Back to Arena
            </Link>
            <Link
              to="/history"
              className="rounded-md bg-navy px-3.5 py-1.5 text-xs font-medium text-white"
            >
              My Negotiations
            </Link>
          </div>
        </Panel>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <MetricTile label="Initial Asking Price" value={formatCurrency(buyerSession.initial_asking_price)} />
          <MetricTile
            label={accepted ? "Agreed Deal Price" : "Current Quote"}
            value={formatCurrency(buyerSession.agreed_price ?? buyerSession.current_seller_price)}
          />
          <MetricTile
            label="Discount Achieved"
            value={formatCurrency(savings)}
          />
          <MetricTile
            label="Rounds Played"
            value={`${buyerSession.current_round} / ${buyerSession.max_rounds}`}
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Panel className="p-5 space-y-3 text-xs">
            <div className="flex items-center gap-1.5 border-b border-subtle pb-2 font-semibold text-ink">
              <Lock className="h-4 w-4 text-navy" />
              <span>Offer Summary</span>
            </div>
            {buyerOffers.length === 0 ? (
              <p className="text-muted">No offers recorded yet.</p>
            ) : (
              <div className="space-y-1.5">
                {buyerOffers.map((o, idx) => (
                  <div
                    key={`${o.round_number}-${o.actor}-${idx}`}
                    className="flex items-center justify-between rounded border border-subtle bg-elevated px-3 py-2"
                  >
                    <span>
                      Round {o.round_number} · <span className="capitalize font-medium">{o.actor}</span>
                    </span>
                    <span className="font-numeric font-semibold text-ink">
                      {formatCurrency(o.amount)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel className="p-5 space-y-3 text-xs">
            <div className="flex items-center gap-1.5 border-b border-subtle pb-2 font-semibold text-ink">
              <FileSearch className="h-4 w-4 text-accent" />
              <span>Cited Product Evidence ({buyerDocs.length})</span>
            </div>
            {buyerDocs.length === 0 ? (
              <p className="text-muted">No public product references were cited in this session.</p>
            ) : (
              <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                {buyerDocs.map((doc, idx) => (
                  <div key={idx} className="rounded border border-subtle bg-elevated p-3 space-y-1">
                    <span className="font-semibold text-ink block">
                      {doc.title || doc.doc_key || "Product Document"}
                    </span>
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

  if (error || !analytics) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10 space-y-3">
        <p className="text-sm text-status-danger">{error || "Results unavailable."}</p>
        <Link to="/developer/analytics" className="text-sm text-accent hover:underline">
          Back to Developer Analytics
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
            to={`/developer/analytics/${analytics.session_id}`}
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
        <MetricTile label="Discount Achieved" value={formatCurrency(savings)} />
        <MetricTile
          label="Rounds Played"
          value={`${analytics.current_round} / ${analytics.max_rounds}`}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Panel className="p-5 space-y-3 text-xs">
          <div className="flex items-center justify-between border-b border-subtle pb-2">
            <span className="font-semibold text-ink inline-flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-accent" />
              Developer Strategy & Model Audit
            </span>
            <StatusBadge tone={trace.was_overridden ? "warning" : "success"}>
              {trace.was_overridden ? "Guardrail Clamped" : "Policy Validated"}
            </StatusBadge>
          </div>

          <p className="text-muted leading-relaxed">
            {String(trace.rationale || "Deterministic margin boundaries enforced across all turns.")}
          </p>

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
                {devTrace.game_theory?.zopa_exists && devTrace.game_theory?.nash_price != null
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
