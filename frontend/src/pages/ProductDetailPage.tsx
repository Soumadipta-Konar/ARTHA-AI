import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, MessageSquarePlus } from "lucide-react";
import { fetchProduct, startNegotiation } from "../api/client";
import type { Product, StrategyType } from "../types/api";

const STRATEGIES: Array<{ value: StrategyType; label: string; note: string }> = [
  { value: "hybrid", label: "Hybrid AI (RL + Game Theory + RAG)", note: "Recommended full autonomous seller" },
  { value: "rl", label: "Reinforcement Learning (Q-Policy)", note: "Learned Q-table action policy" },
  { value: "game_theory", label: "Game Theory (Nash Bargaining)", note: "Asymmetric Nash & payoff optimization" },
  { value: "rule_based", label: "Rule-Based Baseline", note: "Heuristic concession schedule" },
  { value: "fixed_price", label: "Fixed Price Baseline", note: "Non-negotiating list price anchor" },
];

export function ProductDetailPage() {
  const { productId } = useParams<{ productId: string }>();
  const navigate = useNavigate();
  const [product, setProduct] = useState<Product | null>(null);
  const [strategy, setStrategy] = useState<StrategyType>("hybrid");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!productId) return;
    fetchProduct(productId)
      .then((data) => {
        setProduct(data);
        setError(null);
      })
      .catch(() => setError("Product not found or unavailable."))
      .finally(() => setLoading(false));
  }, [productId]);

  async function handleStart() {
    if (!product) return;
    try {
      setSubmitting(true);
      const session = await startNegotiation(product.id, strategy);
      navigate(`/negotiate/${session.session_id}`);
    } catch {
      setError("Could not launch negotiation session.");
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <div className="h-72 animate-pulse rounded-card border border-subtle bg-surface" />
      </div>
    );
  }

  if (error || !product) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 space-y-4">
        <p className="text-status-danger">{error || "Product unavailable."}</p>
        <Link to="/marketplace" className="text-sm text-accent hover:underline">
          Back to Marketplace
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 space-y-6">
      <Link
        to="/marketplace"
        className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Marketplace
      </Link>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-card border border-subtle bg-surface p-6 sm:p-8 shadow-card space-y-6">
          <div className="space-y-2">
            <div className="flex items-center gap-3">
              <span className="rounded bg-accent-soft px-2.5 py-0.5 text-xs font-mono text-accent">
                {product.sku}
              </span>
              <span className="text-xs text-muted">{product.category}</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold text-ink">{product.name}</h1>
            <p className="text-sm sm:text-base text-muted leading-relaxed">{product.description}</p>
          </div>

          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted mb-3">
              Technical Specifications
            </h2>
            <dl className="grid gap-3 sm:grid-cols-2">
              {Object.entries(product.specifications).map(([key, val]) => (
                <div key={key} className="rounded-lg border border-subtle bg-elevated p-3.5">
                  <dt className="text-xs text-muted capitalize">{key.replace(/_/g, " ")}</dt>
                  <dd className="mt-1 text-sm font-semibold text-ink">{String(val)}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>

        <aside className="rounded-card border border-subtle bg-surface p-6 shadow-card space-y-5 h-fit">
          <div>
            <p className="text-xs text-muted">Initial Asking Price</p>
            <p className="text-3xl font-bold text-ink">
              ${product.list_asking_price.toLocaleString()}
            </p>
            <p className="mt-1 text-xs text-muted">
              Reference Market Value: ${product.base_market_price.toLocaleString()}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-lg bg-elevated p-3">
              <span className="text-muted block">Demand Index</span>
              <span className="text-sm font-semibold text-ink">
                {(product.demand_index * 100).toFixed(0)}%
              </span>
            </div>
            <div className="rounded-lg bg-elevated p-3">
              <span className="text-muted block">Competition</span>
              <span className="text-sm font-semibold text-ink">
                {(product.competition_index * 100).toFixed(0)}%
              </span>
            </div>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="strategy-select"
              className="block text-xs font-semibold uppercase tracking-wider text-muted"
            >
              Seller AI Strategy
            </label>
            <select
              id="strategy-select"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as StrategyType)}
              className="w-full rounded-lg border border-subtle bg-elevated px-3 py-2.5 text-sm text-ink focus:border-accent focus:outline-none"
            >
              {STRATEGIES.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <p className="text-xs text-muted">
              {STRATEGIES.find((s) => s.value === strategy)?.note}
            </p>
          </div>

          <button
            type="button"
            disabled={submitting || product.stock_tier === "OUT_OF_STOCK"}
            onClick={handleStart}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-accent px-4 py-3 text-sm font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
          >
            <MessageSquarePlus className="h-4 w-4" />
            {submitting ? "Initializing Session..." : "Start Negotiation"}
          </button>
        </aside>
      </div>
    </div>
  );
}
