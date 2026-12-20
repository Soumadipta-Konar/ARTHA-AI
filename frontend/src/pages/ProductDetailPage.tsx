import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, MessageSquarePlus } from "lucide-react";
import { fetchProduct, startNegotiation } from "../api/client";
import { formatCurrency, Panel, StatusBadge } from "../components/ui";
import type { Product, StrategyType } from "../types/api";

const STRATEGIES: Array<{ value: StrategyType; label: string; note: string }> = [
  {
    value: "agentic",
    label: "Adaptive Agentic (GraphRAG + Nash + RL + Refusal)",
    note: "Recommended multi-agent strategy with strategic memory",
  },
  {
    value: "hybrid",
    label: "Hybrid AI (RL + Game Theory)",
    note: "Autonomous pricing core combining Nash ZOPA and Q-policy",
  },
  {
    value: "rl",
    label: "Reinforcement Learning (Q-Policy)",
    note: "Offline-trained Q-learning action policy",
  },
  {
    value: "game_theory",
    label: "Game Theory (Nash Bargaining)",
    note: "Asymmetric Nash equilibrium & sequential concession curves",
  },
  {
    value: "rule_based",
    label: "Rule-Based Baseline",
    note: "Deterministic time-decay concession schedule",
  },
  {
    value: "fixed_price",
    label: "Fixed Price Baseline",
    note: "Non-negotiating list price anchor",
  },
];

import { useViewerRole } from "../context/RoleContext";

export function ProductDetailPage() {
  const { account, role, workspaceView } = useViewerRole();
  const isDeveloperView = role === "developer" && workspaceView === "developer";
  const { productId } = useParams<{ productId: string }>();
  const navigate = useNavigate();
  const [product, setProduct] = useState<Product | null>(null);
  const [strategy, setStrategy] = useState<StrategyType>("agentic");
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
    if (!account) return navigate("/login", { state: { from: `/products/${product.id}` } });
    try {
      setSubmitting(true);
      const session = await startNegotiation(
        product.id,
        isDeveloperView ? strategy : "agentic"
      );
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
        <p className="text-sm text-status-danger">{error || "Product unavailable."}</p>
        <Link to="/marketplace" className="text-sm text-accent hover:underline">
          Back to Marketplace
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 space-y-5">
      <Link
        to="/marketplace"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-muted hover:text-ink"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Marketplace
      </Link>

      <div className="grid gap-6 lg:grid-cols-3">
        <Panel className="lg:col-span-2 p-6 space-y-6">
          <div className="space-y-2 border-b border-subtle pb-4">
            <div className="flex items-center gap-2.5">
              <StatusBadge tone="blue">{product.sku}</StatusBadge>
              <span className="text-xs text-muted">{product.category}</span>
              <StatusBadge
                tone={
                  product.stock_tier === "IN_STOCK"
                    ? "success"
                    : product.stock_tier === "LOW_STOCK"
                    ? "warning"
                    : "danger"
                }
              >
                {product.stock_tier}
              </StatusBadge>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink">{product.name}</h1>
            <p className="text-sm text-muted leading-relaxed">{product.description}</p>
          </div>

          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-muted mb-3">
              Verified Technical Specifications
            </h2>
            <dl className="grid gap-3 sm:grid-cols-2">
              {Object.entries(product.specifications).map(([key, val]) => (
                <div key={key} className="rounded-md border border-subtle bg-elevated p-3">
                  <dt className="text-xs text-muted capitalize">{key.replace(/_/g, " ")}</dt>
                  <dd className="mt-1 font-numeric text-sm font-semibold text-ink">
                    {String(val)}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        </Panel>

        <Panel className="p-6 space-y-5 h-fit">
          <div>
            <p className="text-xs text-muted">Initial Asking Price</p>
            <p className="font-numeric text-2xl font-semibold text-ink">
              {formatCurrency(product.list_asking_price)}
            </p>
            <p className="mt-1 font-numeric text-xs text-muted">
              Reference Market Value: {formatCurrency(product.base_market_price)}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-md border border-subtle bg-elevated p-2.5">
              <span className="text-muted block">Demand Index</span>
              <span className="font-numeric text-sm font-semibold text-ink">
                {Math.round(product.demand_index * 100)}%
              </span>
            </div>
            <div className="rounded-md border border-subtle bg-elevated p-2.5">
              <span className="text-muted block">Competition</span>
              <span className="font-numeric text-sm font-semibold text-ink">
                {Math.round(product.competition_index * 100)}%
              </span>
            </div>
          </div>

          {isDeveloperView && (
            <div className="space-y-2">
              <label htmlFor="strategy-select" className="text-xs font-semibold text-ink block">
                Developer Strategy Override
              </label>
              <select
                id="strategy-select"
                value={strategy}
                onChange={(e) => setStrategy(e.target.value as StrategyType)}
                className="w-full rounded-md border border-subtle bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
              >
                {STRATEGIES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-muted">
                {STRATEGIES.find((s) => s.value === strategy)?.note}
              </p>
            </div>
          )}

          <button
            type="button"
            onClick={handleStart}
            disabled={submitting || product.stock_tier === "OUT_OF_STOCK"}
            className="w-full inline-flex items-center justify-center gap-2 rounded-md bg-accent px-4 py-2.5 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
          >
            <MessageSquarePlus className="h-4 w-4" />
            {submitting ? "Launching Arena..." : "Launch Negotiation Arena"}
          </button>
        </Panel>
      </div>
    </div>
  );
}
