import { FormEvent, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, FileText, Send, Sparkles, XCircle } from "lucide-react";
import {
  fetchProduct,
  fetchSession,
  fetchSessionHistory,
  submitOffer,
} from "../api/client";
import type {
  MessageHistoryItem,
  NegotiationSession,
  Product,
} from "../types/api";

export function NegotiationPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const [session, setSession] = useState<NegotiationSession | null>(null);
  const [product, setProduct] = useState<Product | null>(null);
  const [messages, setMessages] = useState<MessageHistoryItem[]>([]);
  const [messageInput, setMessageInput] = useState("");
  const [offerInput, setOfferInput] = useState("");
  const [lastAction, setLastAction] = useState<string | null>(null);
  const [lastResponseSource, setLastResponseSource] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadAll(id: string) {
    try {
      const [sess, hist] = await Promise.all([
        fetchSession(id),
        fetchSessionHistory(id),
      ]);
      setSession(sess);
      setMessages(hist.messages);
      const prod = await fetchProduct(sess.product_id);
      setProduct(prod);
      setError(null);
    } catch {
      setError("Failed to load negotiation session.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (sessionId) {
      loadAll(sessionId);
    }
  }, [sessionId]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!sessionId || !session || session.status !== "ACTIVE") return;
    const trimmed = messageInput.trim();
    if (!trimmed) return;

    const numericOffer = offerInput.trim() ? Number(offerInput) : null;
    if (numericOffer !== null && (Number.isNaN(numericOffer) || numericOffer <= 0)) {
      setError("Offer amount must be a positive number.");
      return;
    }

    try {
      setSending(true);
      setError(null);
      const idemKey = `turn-${session.current_round + 1}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      const turn = await submitOffer(sessionId, trimmed, numericOffer, idemKey);
      setLastAction(turn.seller_action);
      setLastResponseSource(turn.response_source ?? null);
      setMessageInput("");
      setOfferInput("");
      await loadAll(sessionId);
    } catch (err: any) {
      setError(err?.response?.data?.message || err?.response?.data?.detail || "Could not process negotiation turn.");
    } finally {
      setSending(false);
    }
  }

  async function handleAcceptCurrentPrice() {
    if (!sessionId || !session || session.status !== "ACTIVE") return;
    try {
      setSending(true);
      setError(null);
      const price = session.current_seller_price;
      const idemKey = `accept-${session.current_round + 1}-${Date.now()}`;
      const turn = await submitOffer(
        sessionId,
        `I accept your price of $${price.toFixed(2)}.`,
        price,
        idemKey
      );
      setLastAction(turn.seller_action);
      setLastResponseSource(turn.response_source ?? null);
      await loadAll(sessionId);
    } catch (err: any) {
      setError(err?.response?.data?.message || err?.response?.data?.detail || "Failed to submit acceptance.");
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <div className="h-96 animate-pulse rounded-card border border-subtle bg-surface" />
      </div>
    );
  }

  if (!session) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-10 text-center space-y-3">
        <p className="text-status-danger">{error || "Session not found."}</p>
        <Link to="/marketplace" className="text-sm text-accent hover:underline">
          Return to Marketplace
        </Link>
      </div>
    );
  }

  const progressPct = Math.min(100, Math.round((session.current_round / session.max_rounds) * 100));
  const isActive = session.status === "ACTIVE";
  const isAccepted = session.status === "ACCEPTED";

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Sidebar: Product & Live Pricing Telemetry */}
        <aside className="lg:col-span-4 space-y-4">
          <div className="rounded-card border border-subtle bg-surface p-5 shadow-card space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className="text-xs font-mono text-accent-secondary">
                  {session.product_sku}
                </span>
                <h1 className="text-lg font-bold text-ink">{session.product_name}</h1>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                  isAccepted
                    ? "bg-status-success/15 text-status-success"
                    : session.status === "FAILED"
                      ? "bg-status-danger/15 text-status-danger"
                      : "bg-accent-soft text-accent"
                }`}
              >
                {session.status}
              </span>
            </div>

            {product && (
              <p className="text-xs text-muted leading-relaxed">{product.description}</p>
            )}

            <div className="grid grid-cols-2 gap-3 pt-2">
              <div className="rounded-lg bg-elevated p-3">
                <p className="text-[11px] text-muted">Initial Ask</p>
                <p className="text-base font-semibold text-ink">
                  ${session.initial_asking_price.toLocaleString()}
                </p>
              </div>
              <div className="rounded-lg bg-elevated p-3">
                <p className="text-[11px] text-muted">Seller Counter</p>
                <p className="text-base font-bold text-accent-secondary">
                  ${session.current_seller_price.toLocaleString()}
                </p>
              </div>
              <div className="rounded-lg bg-elevated p-3">
                <p className="text-[11px] text-muted">Your Last Offer</p>
                <p className="text-base font-semibold text-ink">
                  {session.current_buyer_offer
                    ? `$${session.current_buyer_offer.toLocaleString()}`
                    : "—"}
                </p>
              </div>
              <div className="rounded-lg bg-elevated p-3">
                <p className="text-[11px] text-muted">Strategy Mode</p>
                <p className="text-sm font-semibold text-ink uppercase">
                  {session.active_strategy.replace("_", " ")}
                </p>
              </div>
            </div>

            {/* Negotiation Progress */}
            <div className="space-y-1.5 pt-2">
              <div className="flex justify-between text-xs">
                <span className="text-muted">Negotiation Progress</span>
                <span className="font-medium text-ink">
                  Round {session.current_round} / {session.max_rounds}
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-elevated">
                <div
                  className="h-full bg-accent transition-all duration-300"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
              {lastAction && (
                <p className="text-[11px] text-muted pt-1">
                  Latest Seller Action: <span className="text-ink font-medium">{lastAction}</span>
                  {lastResponseSource === "deterministic_fallback" && (
                    <span className="ml-2 rounded bg-elevated px-1.5 py-0.5 text-[10px] text-muted">
                      Offline Fallback
                    </span>
                  )}
                </p>
              )}
            </div>

            {isActive ? (
              <button
                type="button"
                disabled={sending}
                onClick={handleAcceptCurrentPrice}
                className="w-full rounded-lg border border-status-success/40 bg-status-success/15 px-3 py-2 text-xs font-semibold text-status-success transition hover:bg-status-success/25 disabled:opacity-50"
              >
                Accept Current Seller Price (${session.current_seller_price.toLocaleString()})
              </button>
            ) : (
              <div className="flex flex-col gap-2 pt-2">
                <Link
                  to={`/results/${session.session_id}`}
                  className="w-full rounded-lg bg-accent px-4 py-2.5 text-center text-sm font-semibold text-white hover:opacity-90"
                >
                  View Deal Results & XAI
                </Link>
                <Link
                  to={`/analytics/${session.session_id}`}
                  className="w-full rounded-lg border border-subtle bg-elevated px-4 py-2 text-center text-sm font-medium text-ink hover:border-accent/50"
                >
                  Open Price & Strategy Analytics
                </Link>
              </div>
            )}
          </div>
        </aside>

        {/* Main Chat & Offer Workspace */}
        <section className="lg:col-span-8 flex flex-col rounded-card border border-subtle bg-surface shadow-card overflow-hidden min-h-[540px]">
          <div className="border-b border-subtle px-5 py-3.5 flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Sparkles className="h-4 w-4 text-accent" />
              Live Negotiation Channel
            </div>
            <Link
              to={`/analytics/${session.session_id}`}
              className="text-xs text-accent hover:underline"
            >
              Live Analytics
            </Link>
          </div>

          <div className="flex-1 overflow-y-auto p-5 space-y-4 max-h-[460px]">
            {messages.map((msg, idx) => {
              const isBuyer = msg.sender === "buyer";
              return (
                <div
                  key={`${msg.round_number}-${msg.sender}-${idx}`}
                  className={`flex flex-col ${isBuyer ? "items-end" : "items-start"}`}
                >
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                      isBuyer
                        ? "bg-accent text-white rounded-br-sm"
                        : "border border-subtle bg-elevated text-ink rounded-bl-sm"
                    }`}
                  >
                    <div className="mb-1 flex items-center gap-2 text-[11px] opacity-75">
                      <span>{isBuyer ? "You (Buyer)" : "AI Seller"}</span>
                      <span>• Round {msg.round_number}</span>
                    </div>
                    <p>{msg.content}</p>

                    {!isBuyer && msg.retrieved_doc_refs && msg.retrieved_doc_refs.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-subtle/60 pt-2">
                        {msg.retrieved_doc_refs.map((ref, rIdx) => (
                          <span
                            key={rIdx}
                            className="inline-flex items-center gap-1 rounded bg-surface px-2 py-0.5 text-[10px] text-muted"
                          >
                            <FileText className="h-3 w-3 text-accent-secondary" />
                            {ref.doc_key} ({ref.section})
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {!isActive && (
            <div
              className={`mx-5 mb-3 flex items-center justify-between rounded-lg border px-4 py-3 text-sm ${
                isAccepted
                  ? "border-status-success/40 bg-status-success/10 text-status-success"
                  : "border-status-danger/40 bg-status-danger/10 text-status-danger"
              }`}
            >
              <div className="flex items-center gap-2 font-medium">
                {isAccepted ? (
                  <CheckCircle2 className="h-5 w-5" />
                ) : (
                  <XCircle className="h-5 w-5" />
                )}
                <span>
                  {isAccepted
                    ? `Agreement reached at $${session.agreed_price?.toLocaleString()}!`
                    : "Negotiation ended without agreement."}
                </span>
              </div>
              <Link to={`/results/${session.session_id}`} className="underline font-semibold">
                Inspect XAI Report
              </Link>
            </div>
          )}

          {error && (
            <div className="mx-5 mb-2 rounded-lg border border-status-danger/40 bg-status-danger/10 px-3 py-2 text-xs text-status-danger">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="border-t border-subtle bg-elevated/50 p-4 space-y-3">
            {isActive && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="text-muted">Quick Offer:</span>
                {[0.82, 0.90, 0.95].map((mult) => {
                  const val = Math.round(session.current_seller_price * mult);
                  return (
                    <button
                      key={mult}
                      type="button"
                      onClick={() => {
                        setOfferInput(String(val));
                        if (!messageInput) {
                          setMessageInput(`Can we close this at $${val}?`);
                        }
                      }}
                      className="rounded-md border border-subtle bg-surface px-2.5 py-1 text-ink hover:border-accent"
                    >
                      ${val.toLocaleString()} ({Math.round(mult * 100)}%)
                    </button>
                  );
                })}
              </div>
            )}

            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                type="number"
                step="0.01"
                min="1"
                disabled={!isActive || sending}
                value={offerInput}
                onChange={(e) => setOfferInput(e.target.value)}
                placeholder="Offer ($)"
                aria-label="Offer amount"
                className="sm:w-36 rounded-lg border border-subtle bg-surface px-3 py-2.5 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none disabled:opacity-50"
              />
              <input
                type="text"
                disabled={!isActive || sending}
                value={messageInput}
                onChange={(e) => setMessageInput(e.target.value)}
                placeholder={
                  isActive
                    ? "Ask about specs or state your counteroffer..."
                    : "Negotiation session closed."
                }
                aria-label="Buyer message"
                className="flex-1 rounded-lg border border-subtle bg-surface px-3 py-2.5 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={!isActive || sending || !messageInput.trim()}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
                {sending ? "Sending..." : "Send"}
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
