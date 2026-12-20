import { FormEvent, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  FileText,
  GitBranch,
  Lock,
  Send,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import {
  fetchProduct,
  fetchProducts,
  fetchSession,
  fetchSessionHistory,
  fetchSessions,
  fetchSessionTrace,
  startNegotiation,
  submitOffer,
} from "../api/client";
import { formatCompactCurrency, formatCurrency, Panel, StatusBadge } from "../components/ui";
import { TypingDots } from "../animations/motion";
import { useViewerRole } from "../context/RoleContext";
import type {
  MessageHistoryItem,
  NegotiationSession,
  OfferHistoryItem,
  Product,
  RoleFilteredTraceResponse,
  TurnOfferResponse,
} from "../types/api";

export function NegotiationPage() {
  const { sessionId } = useParams<{ sessionId?: string }>();
  const navigate = useNavigate();
  const { role, workspaceView } = useViewerRole();
  const isDeveloperView = role === "developer" && workspaceView === "developer";

  const [session, setSession] = useState<NegotiationSession | null>(null);
  const [product, setProduct] = useState<Product | null>(null);
  const [messages, setMessages] = useState<MessageHistoryItem[]>([]);
  const [offers, setOffers] = useState<OfferHistoryItem[]>([]);
  const [trace, setTrace] = useState<RoleFilteredTraceResponse | null>(null);
  const [lastTurn, setLastTurn] = useState<TurnOfferResponse | null>(null);

  const [recentSessions, setRecentSessions] = useState<NegotiationSession[]>([]);
  const [catalog, setCatalog] = useState<Product[]>([]);
  const [launchingId, setLaunchingId] = useState<string | null>(null);

  const [inspectorTab, setInspectorTab] = useState<"trace" | "evidence" | "graph">("trace");
  const [messageInput, setMessageInput] = useState("");
  const [offerInput, setOfferInput] = useState("");
  const autoFilledOfferRef = useRef<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadSessionWorkspace(id: string) {
    try {
      const [sess, hist, tr] = await Promise.all([
        fetchSession(id),
        fetchSessionHistory(id),
        fetchSessionTrace(id, isDeveloperView ? "developer" : "buyer").catch(() => null),
      ]);
      setSession(sess);
      setMessages(hist.messages);
      setOffers(hist.offers);
      setTrace(tr);
      const prod = await fetchProduct(sess.product_id);
      setProduct(prod);
      setError(null);
    } catch {
      setError("Failed to load negotiation workspace.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setLoading(true);
    if (!sessionId) {
      Promise.all([
        fetchProducts().then(setCatalog).catch(() => []),
        fetchSessions(10)
          .then((list) => setRecentSessions(list || []))
          .catch(() => []),
      ]).finally(() => setLoading(false));
      return;
    }
    loadSessionWorkspace(sessionId);
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId) return;
    fetchSessionTrace(sessionId, isDeveloperView ? "developer" : "buyer")
      .then(setTrace)
      .catch(() => {});
  }, [isDeveloperView, sessionId]);

  async function handleStartFromLobby(productId: string) {
    try {
      setLaunchingId(productId);
      const created = await startNegotiation(productId, "agentic");
      navigate(`/negotiate/${created.session_id}`);
    } catch {
      setError("Unable to start negotiation.");
    } finally {
      setLaunchingId(null);
    }
  }

  async function handleSendMove(e: FormEvent) {
    e.preventDefault();
    if (!sessionId || !messageInput.trim() || sending) return;
    const numericOffer = offerInput.trim() ? Number(offerInput) : null;
    if (offerInput.trim() && (Number.isNaN(numericOffer) || (numericOffer ?? 0) <= 0)) {
      setError("Offer amount must be a valid positive number.");
      return;
    }

    try {
      setSending(true);
      setError(null);
      const nextRound = (session?.current_round ?? 0) + 1;
      const suffix =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
      const idempotencyKey = `turn-${nextRound}-${suffix}`;
      const res = await submitOffer(sessionId, messageInput.trim(), numericOffer, idempotencyKey);
      setLastTurn(res);
      setMessageInput("");
      setOfferInput("");
      autoFilledOfferRef.current = null;
      await loadSessionWorkspace(sessionId);
    } catch (err: unknown) {
      const maybeAxios = err as {
        code?: string;
        response?: { status?: number; data?: { detail?: string } };
      };
      const statusCode = maybeAxios?.response?.status;
      const detail = maybeAxios?.response?.data?.detail;
      if (statusCode === 401) {
        setError("Session expired — please sign in again.");
      } else if (statusCode === 409) {
        setError(detail || "Session closed or updated concurrently. Refreshing...");
        await loadSessionWorkspace(sessionId);
      } else if (maybeAxios?.code === "ECONNABORTED") {
        setError("Request timed out waiting for the server. Please retry.");
      } else if (detail) {
        setError(detail);
      } else {
        setError("Failed to submit offer. Verify session is still active.");
      }
    } finally {
      setSending(false);
    }
  }

  function applyQuickMove(text: string, amount?: number) {
    setMessageInput(text);
    if (amount !== undefined && amount > 0) {
      const formatted = amount.toFixed(2);
      autoFilledOfferRef.current = formatted;
      setOfferInput(formatted);
    } else {
      autoFilledOfferRef.current = null;
      setOfferInput("");
    }
  }

  if (loading) {
    return (
      <div className="arena-page mx-auto max-w-[1440px] px-4 py-8 sm:px-6">
        <div className="h-[560px] animate-pulse rounded-card border border-subtle bg-surface" />
      </div>
    );
  }

  if (!sessionId) {
    return (
      <div className="arena-page mx-auto max-w-[1440px] px-4 py-8 sm:px-6 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-2">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink">Negotiation Arena</h1>
            <p className="text-sm text-muted">
              Resume an active or completed negotiation session, or open a new session below.
            </p>
          </div>
          <Link to="/marketplace" className="text-xs font-medium text-accent hover:underline">
            Browse full Marketplace →
          </Link>
        </div>

        {recentSessions.length > 0 && (
          <Panel className="p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">Recent Sessions</h2>
            <div className="divide-y divide-subtle">
              {recentSessions.map((item) => (
                <div
                  key={item.session_id}
                  className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                >
                  <div>
                    <p className="font-semibold text-ink">
                      {item.product_name}{" "}
                      <span className="font-numeric text-muted">({item.product_sku})</span>
                    </p>
                    <p className="text-muted">
                      {isDeveloperView && (
                        <>Strategy: <span className="text-ink font-medium">{item.active_strategy}</span> · </>
                      )}
                      Round{" "}
                      <span className="font-numeric">
                        {item.current_round}/{item.max_rounds}
                      </span>{" "}
                      · Current Quote{" "}
                      <span className="font-numeric font-medium text-ink">
                        {formatCurrency(item.agreed_price ?? item.current_seller_price)}
                      </span>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge
                      tone={
                        item.status === "ACCEPTED"
                          ? "success"
                          : item.status === "FAILED"
                          ? "danger"
                          : "blue"
                      }
                    >
                      {item.status}
                    </StatusBadge>
                    <Link
                      to={`/negotiate/${item.session_id}`}
                      className="inline-flex items-center gap-1 rounded-md bg-navy px-3 py-1.5 text-xs font-medium text-white hover:bg-ink/90"
                    >
                      Open Arena <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </Panel>
        )}

        <Panel className="p-5 space-y-3">
          <h2 className="text-sm font-semibold text-ink">Quick-Launch New Negotiation</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {catalog.slice(0, 6).map((item) => (
              <div
                key={item.id}
                className="rounded-md border border-subtle bg-elevated p-3.5 flex flex-col justify-between gap-3"
              >
                <div>
                  <span className="font-numeric text-[11px] text-muted">{item.sku}</span>
                  <p className="text-sm font-semibold text-ink">{item.name}</p>
                  <p className="font-numeric text-xs text-muted mt-0.5">
                    Asking {formatCompactCurrency(item.list_asking_price)}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => handleStartFromLobby(item.id)}
                  disabled={launchingId === item.id}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-accent-hover disabled:opacity-50"
                >
                  {launchingId === item.id ? "Starting..." : "Enter Arena"}
                </button>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    );
  }

  if (!session) {
    return (
      <div className="arena-page mx-auto max-w-4xl px-4 py-10 space-y-3">
        <p className="text-sm text-status-danger">{error || "Session not found."}</p>
        <Link to="/marketplace" className="text-sm text-accent hover:underline">
          Return to Marketplace
        </Link>
      </div>
    );
  }

  const isClosed = session.status !== "ACTIVE" || session.owned === false;
  const roundPercent = Math.min(100, Math.round((session.current_round / session.max_rounds) * 100));
  const retrievedRefs = trace?.retrieved_doc_refs?.length
    ? trace.retrieved_doc_refs
    : lastTurn?.retrieved_doc_refs || [];
  const graphFacts = trace?.graph_facts || [];
  const devTrace = trace?.decision_trace;

  return (
    <div className="arena-page mx-auto max-w-[1440px] px-4 py-5 sm:px-6 space-y-4">
      <Panel className="px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <StatusBadge tone="navy">{session.product_sku}</StatusBadge>
          <h1 className="text-sm sm:text-base font-semibold text-ink">{session.product_name}</h1>
          {isDeveloperView && (
            <span className="text-xs text-muted">· Strategy: {session.active_strategy}</span>
          )}
        </div>

        <div className="flex items-center gap-2.5">
          <StatusBadge
            tone={
              session.status === "ACCEPTED"
                ? "success"
                : session.status === "FAILED"
                ? "danger"
                : "blue"
            }
          >
            {session.status}
          </StatusBadge>
          <span className="font-numeric text-xs text-muted">
            Round {session.current_round} / {session.max_rounds}
          </span>
          {isDeveloperView && lastTurn?.fallback_used && (
            <StatusBadge tone="warning">Offline Fallback</StatusBadge>
          )}
          <Link
            to={isDeveloperView ? `/developer/results/${session.session_id}` : `/results/${session.session_id}`}
            className="rounded-md border border-subtle bg-surface px-2.5 py-1 text-xs font-medium text-ink hover:bg-elevated"
          >
            {isDeveloperView ? "Post-Game Debrief" : "Outcome"}
          </Link>
        </div>
      </Panel>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* LEFT COLUMN: Product Info, Deal Context, Offer History */}
        <aside className="lg:col-span-3 space-y-4">
          <Panel className="p-4 space-y-3.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-ink">Deal Context</span>
              <span className="font-numeric text-[11px] text-muted">{roundPercent}% complete</span>
            </div>
            <div className="h-1.5 w-full rounded-full bg-elevated overflow-hidden">
              <div
                className="h-full bg-accent transition-all"
                style={{ width: `${roundPercent}%` }}
              />
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-md border border-subtle bg-elevated p-2.5">
                <span className="text-muted block">Asking Price</span>
                <span className="font-numeric font-semibold text-ink">
                  {formatCurrency(session.initial_asking_price)}
                </span>
              </div>
              <div className="rounded-md border border-subtle bg-accent-soft p-2.5">
                <span className="text-accent block">Seller Quote</span>
                <span className="font-numeric font-semibold text-ink">
                  {formatCurrency(session.current_seller_price)}
                </span>
              </div>
              <div className="rounded-md border border-subtle bg-elevated p-2.5">
                <span className="text-muted block">Last Buyer Offer</span>
                <span className="font-numeric font-semibold text-ink">
                  {formatCurrency(session.current_buyer_offer)}
                </span>
              </div>
              <div className="rounded-md border border-subtle bg-elevated p-2.5">
                <span className="text-muted block">Stock Tier</span>
                <span className="font-medium text-ink">{product?.stock_tier || "ACTIVE"}</span>
              </div>
            </div>

            {product && (
              <div className="pt-2 border-t border-subtle space-y-1.5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                  Product Specifications
                </p>
                <dl className="space-y-1 text-xs">
                  {Object.entries(product.specifications)
                    .slice(0, 4)
                    .map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-2">
                        <dt className="text-muted capitalize truncate">{k.replace(/_/g, " ")}</dt>
                        <dd className="font-numeric text-ink shrink-0">{String(v)}</dd>
                      </div>
                    ))}
                </dl>
              </div>
            )}
          </Panel>

          <Panel className="p-4 space-y-2.5">
            <h2 className="text-xs font-semibold text-ink">Offer Timeline</h2>
            {offers.length === 0 ? (
              <p className="text-xs text-muted">No counteroffers submitted yet.</p>
            ) : (
              <div className="space-y-1.5 max-h-60 overflow-y-auto pr-1">
                {offers.map((offer, idx) => (
                  <div
                    key={`${offer.round_number}-${offer.actor}-${idx}`}
                    className="offer-in flex items-center justify-between rounded border border-subtle bg-elevated px-2.5 py-1.5 text-xs"
                  >
                    <div>
                      <span className="font-numeric text-muted">R{offer.round_number}</span>{" "}
                      <span className="font-medium text-ink capitalize">{offer.actor}</span>
                      <span className="ml-1.5 text-[11px] text-muted">{offer.action_taken}</span>
                    </div>
                    <span className="font-numeric font-semibold text-ink">
                      {formatCurrency(offer.amount)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </aside>

        {/* CENTER COLUMN: Conversation & Offer Controls */}
        <section className="lg:col-span-5">
          <Panel className="flex flex-col h-[640px] overflow-hidden">
            <div className="border-b border-subtle px-4 py-2.5 flex items-center justify-between bg-elevated">
              <span className="text-xs font-semibold text-ink">Negotiation Thread</span>
              {isDeveloperView && lastTurn && (
                <span className="font-numeric text-[11px] text-muted">
                  Last Action: {lastTurn.seller_action}
                </span>
              )}
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-canvas">
              {messages.map((msg, idx) => {
                const isBuyer = msg.sender === "buyer";
                return (
                  <div
                    key={`${msg.round_number}-${idx}`}
                    className={`flex ${isBuyer ? "justify-end msg-in-right" : "justify-start msg-in-left"}`}
                  >
                    <div
                      className={`max-w-[88%] rounded-md border px-3.5 py-2.5 text-xs sm:text-sm space-y-1.5 ${
                        isBuyer
                          ? "border-navy bg-navy text-white"
                          : "border-subtle bg-surface text-ink"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-3 text-[11px] opacity-75">
                        <span className="font-medium uppercase">{msg.sender}</span>
                        <span className="font-numeric">Round {msg.round_number}</span>
                      </div>
                      <p className="leading-relaxed">{msg.content}</p>
                      {!isBuyer && msg.retrieved_doc_refs?.length > 0 && (
                        <div className="pt-1 border-t border-subtle flex flex-wrap gap-1">
                          {msg.retrieved_doc_refs.slice(0, 3).map((ref, rIdx) => (
                            <span
                              key={rIdx}
                              className="inline-flex items-center gap-1 rounded bg-accent-soft px-1.5 py-0.5 text-[10px] font-medium text-accent"
                            >
                              <FileText className="h-2.5 w-2.5" />
                              {ref.doc_key || ref.title || "Verified source"}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}

              {sending && (
                <div className="flex justify-start msg-in-left"><TypingDots /></div>
              )}

              {session.status === "ACCEPTED" && (
                <div className="rounded-md border border-status-success/30 bg-emerald-50 p-3 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2 text-status-success font-medium">
                    <CheckCircle2 className="h-4 w-4" />
                    Agreement closed at{" "}
                    <span className="font-numeric font-semibold">
                      {formatCurrency(session.agreed_price)}
                    </span>
                  </div>
                  <Link
                    to={isDeveloperView ? `/developer/results/${session.session_id}` : `/results/${session.session_id}`}
                    className="font-medium text-accent hover:underline"
                  >
                    {isDeveloperView ? "Open Debrief →" : "View Outcome →"}
                  </Link>
                </div>
              )}

              {session.status === "FAILED" && (
                <div className="rounded-md border border-status-danger/30 bg-red-50 p-3 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2 text-status-danger font-medium">
                    <XCircle className="h-4 w-4" />
                    Negotiation ended without agreement.
                  </div>
                  <Link
                    to={isDeveloperView ? `/developer/results/${session.session_id}` : `/results/${session.session_id}`}
                    className="font-medium text-accent hover:underline"
                  >
                    {isDeveloperView ? "Open Debrief →" : "View Outcome →"}
                  </Link>
                </div>
              )}
            </div>

            <form
              onSubmit={handleSendMove}
              className="border-t border-subtle bg-surface p-3.5 space-y-2.5"
            >
              {error && <p className="text-xs text-status-danger">{error}</p>}

              {!isClosed && (
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      applyQuickMove(
                        "What warranty, compliance, and delivery SLAs cover this unit?"
                      )
                    }
                    className="rounded border border-subtle bg-elevated px-2 py-1 text-[11px] font-medium text-ink hover:border-strong"
                  >
                    Ask Warranty & Specs
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      applyQuickMove(
                        `Could we close today at ${formatCurrency(
                          session.current_seller_price * 0.92
                        )}?`,
                        session.current_seller_price * 0.92
                      )
                    }
                    className="rounded border border-subtle bg-elevated px-2 py-1 text-[11px] font-medium text-ink hover:border-strong"
                  >
                    Counter -8% ({formatCurrency(session.current_seller_price * 0.92)})
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      applyQuickMove(
                        `We accept your figure of ${formatCurrency(
                          session.current_seller_price
                        )}.`,
                        session.current_seller_price
                      )
                    }
                    className="rounded border border-accent/30 bg-accent-soft px-2 py-1 text-[11px] font-medium text-accent"
                  >
                    Accept {formatCurrency(session.current_seller_price)}
                  </button>
                </div>
              )}

              {session.status === "ACTIVE" && session.owned === false && (
                <p className="rounded-md border border-subtle bg-elevated px-3 py-1.5 text-[11px] text-muted">
                  Read-only inspection: only the session owner can submit offers. Open{" "}
                  <Link to="/marketplace" className="font-medium text-accent hover:underline">
                    Marketplace
                  </Link>{" "}
                  to start your own negotiation.
                </p>
              )}

              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="number"
                  step="0.01"
                  min="1"
                  value={offerInput}
                  onChange={(e) => {
                    autoFilledOfferRef.current = null;
                    setOfferInput(e.target.value);
                  }}
                  disabled={isClosed || sending}
                  placeholder="Offer in ₹ (optional)"
                  aria-label="Numerical offer in INR"
                  className="sm:w-44 rounded-md border border-subtle bg-canvas px-3 py-2 font-numeric text-xs text-ink placeholder:text-muted focus:border-accent focus:outline-none disabled:opacity-50"
                />
                <input
                  type="text"
                  value={messageInput}
                  onChange={(e) => {
                    setMessageInput(e.target.value);
                    if (
                      autoFilledOfferRef.current !== null &&
                      offerInput === autoFilledOfferRef.current
                    ) {
                      autoFilledOfferRef.current = null;
                      setOfferInput("");
                    }
                  }}
                  disabled={isClosed || sending}
                  placeholder={
                    isClosed
                      ? "Read-only negotiation"
                      : "Write your negotiation move or technical question..."
                  }
                  aria-label="Buyer message"
                  className="flex-1 rounded-md border border-subtle bg-canvas px-3 py-2 text-xs sm:text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none disabled:opacity-50"
                />
                <button
                  type="submit"
                  disabled={isClosed || sending || !messageInput.trim()}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-accent-hover disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" />
                  {sending ? "Sending..." : "Submit"}
                </button>
              </div>
            </form>
          </Panel>
        </section>

        {/* RIGHT COLUMN: Public Product Evidence (buyers) OR Developer Trace Inspector */}
        <aside className="lg:col-span-4 space-y-3">
          {!isDeveloperView ? (
            <Panel className="overflow-hidden">
              <div className="border-b border-subtle bg-elevated px-3.5 py-2.5 flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <Lock className="h-3.5 w-3.5 text-navy" />
                  <span>Public Product Evidence</span>
                </div>
                <StatusBadge tone="neutral">Buyer Safe</StatusBadge>
              </div>
              <div className="p-4 text-xs space-y-3 max-h-[550px] overflow-y-auto">
                <div className="rounded-md border border-subtle bg-elevated p-3 space-y-1">
                  <div className="flex items-center gap-1.5 font-medium text-ink">
                    <ShieldCheck className="h-3.5 w-3.5 text-status-success" />
                    Verified Listing Terms
                  </div>
                  <p className="text-[11px] text-muted">
                    Citations below come from public product specifications and warranty documentation.
                  </p>
                </div>
                {retrievedRefs.length === 0 ? (
                  <p className="text-muted">
                    Ask a question about specifications or warranty terms to see cited product evidence here.
                  </p>
                ) : (
                  retrievedRefs.map((ref, idx) => (
                    <div key={idx} className="rounded-md border border-subtle bg-elevated p-3 space-y-1">
                      <span className="font-semibold text-ink block">
                        {ref.title || ref.doc_key || `Product Reference ${idx + 1}`}
                      </span>
                      {ref.section && (
                        <p className="text-[11px] text-muted">Section: {ref.section}</p>
                      )}
                      {ref.excerpt && (
                        <p className="text-xs text-ink leading-relaxed">{ref.excerpt}</p>
                      )}
                    </div>
                  ))
                )}
              </div>
            </Panel>
          ) : (
          <Panel className="overflow-hidden">
            <div className="border-b border-subtle bg-elevated px-3.5 py-2.5 flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                <Cpu className="h-3.5 w-3.5 text-accent" />
                <span>Developer Trace Inspector</span>
              </div>
              <StatusBadge tone="blue">Developer</StatusBadge>
            </div>

            <div className="flex border-b border-subtle text-xs">
              {(["trace", "evidence", "graph"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setInspectorTab(tab)}
                  className={`flex-1 py-2 font-medium capitalize transition-colors ${
                    inspectorTab === tab
                      ? "border-b-2 border-accent text-accent bg-surface"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  {tab === "evidence"
                    ? `Evidence (${retrievedRefs.length})`
                    : tab === "graph"
                    ? `Graph (${graphFacts.length})`
                    : "Agent Trace"}
                </button>
              ))}
            </div>

            <div className="p-4 text-xs space-y-3 max-h-[550px] overflow-y-auto">
              {inspectorTab === "trace" && (
                <>
                  <div className="rounded-md border border-subtle bg-elevated p-3 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-ink inline-flex items-center gap-1.5">
                        <ShieldCheck className="h-3.5 w-3.5 text-status-success" />
                        Financial Guardrail
                      </span>
                      <StatusBadge tone={trace?.was_overridden ? "warning" : "success"}>
                        {trace?.was_overridden ? "Clamped to Policy" : "Verified"}
                      </StatusBadge>
                    </div>
                    <p className="text-[11px] text-muted">
                      Seller floor price & internal profit thresholds remain isolated from buyer payloads.
                    </p>
                  </div>

                  {devTrace ? (
                    <div className="space-y-3">
                      <dl className="space-y-1.5">
                        <div className="flex justify-between border-b border-subtle pb-1">
                          <dt className="text-muted">Orchestrator</dt>
                          <dd className="font-numeric text-ink">{devTrace.orchestrator || "—"}</dd>
                        </div>
                        <div className="flex justify-between border-b border-subtle pb-1">
                          <dt className="text-muted">Detected Intent</dt>
                          <dd className="font-numeric text-ink">{devTrace.intent || "—"}</dd>
                        </div>
                        <div className="flex justify-between border-b border-subtle pb-1">
                          <dt className="text-muted">LLM Provider / Model</dt>
                          <dd className="font-numeric text-ink">
                            {devTrace.llm_provider || "fallback"} ({devTrace.llm_model || "template"})
                          </dd>
                        </div>
                        <div className="flex justify-between border-b border-subtle pb-1">
                          <dt className="text-muted">Turn / LLM Latency</dt>
                          <dd className="font-numeric text-ink">
                            {devTrace.latency_ms ?? 0}ms / {devTrace.llm_latency_ms ?? 0}ms
                          </dd>
                        </div>
                        <div className="flex justify-between">
                          <dt className="text-muted">Tactical Posture</dt>
                          <dd className="font-numeric text-accent font-medium">
                            {devTrace.tactical_posture || "—"}
                          </dd>
                        </div>
                      </dl>

                      <div>
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-muted mb-1.5">
                          Executed Tools
                        </p>
                        <div className="flex flex-wrap gap-1.5">
                          {(devTrace.selected_tools || []).map((t: string) => (
                            <StatusBadge key={t} tone="blue">
                              {t}
                            </StatusBadge>
                          ))}
                        </div>
                      </div>

                      {Array.isArray(devTrace.agent_events) && devTrace.agent_events.length > 0 && (
                        <div>
                          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted mb-1.5">
                            Tool Execution Events
                          </p>
                          <div className="space-y-1">
                            {devTrace.agent_events.map((ev: any, idx: number) => (
                              <div
                                key={idx}
                                className="rounded border border-subtle bg-elevated px-2.5 py-1.5 flex justify-between items-center"
                              >
                                <span className="font-numeric text-ink">
                                  {ev.tool_name || ev.node || `event-${idx + 1}`}
                                </span>
                                <span className="font-numeric text-[11px] text-muted">
                                  {ev.status || "ok"}
                                  {ev.duration_ms ? ` · ${ev.duration_ms}ms` : ""}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-muted">
                      Submit a buyer move to inspect live LangGraph execution telemetry.
                    </p>
                  )}
                </>
              )}

              {inspectorTab === "evidence" && (
                <div className="space-y-2.5">
                  {retrievedRefs.length === 0 ? (
                    <p className="text-muted">
                      No Hybrid RAG specification chunks retrieved for this turn.
                    </p>
                  ) : (
                    retrievedRefs.map((ref, idx) => (
                      <div key={idx} className="rounded-md border border-subtle bg-elevated p-3 space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-ink">
                            {ref.doc_key || ref.title || `Source ${idx + 1}`}
                          </span>
                          {ref.rerank_score !== undefined && ref.rerank_score !== null && (
                            <span className="font-numeric text-[11px] text-accent">
                              Score {Number(ref.rerank_score).toFixed(3)}
                            </span>
                          )}
                        </div>
                        {ref.section && (
                          <p className="text-[11px] text-muted">Section: {ref.section}</p>
                        )}
                        {ref.excerpt && (
                          <p className="text-xs text-ink leading-relaxed">{ref.excerpt}</p>
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}

              {inspectorTab === "graph" && (
                <div className="space-y-2.5">
                  {graphFacts.length === 0 ? (
                    <div className="space-y-2 text-muted">
                      <p>No Knowledge Graph hops triggered on this turn yet.</p>
                      <Link
                        to="/developer/graph"
                        className="inline-flex items-center gap-1 text-accent hover:underline"
                      >
                        <GitBranch className="h-3.5 w-3.5" /> Open Full Knowledge Graph Explorer →
                      </Link>
                    </div>
                  ) : (
                    graphFacts.map((fact: any, idx: number) => (
                      <div key={idx} className="rounded-md border border-subtle bg-elevated p-2.5">
                        <span className="font-medium text-ink">{fact.source_name || fact.source_id}</span>{" "}
                        <span className="font-numeric text-[11px] text-accent">
                          -[{fact.rel_type}]-&gt;
                        </span>{" "}
                        <span className="font-medium text-ink">{fact.target_name || fact.target_id}</span>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          </Panel>
          )}
        </aside>
      </div>
    </div>
  );
}
