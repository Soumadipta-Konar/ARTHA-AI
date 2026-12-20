import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, Columns2, Search, X } from "lucide-react";
import { fetchProducts, startNegotiation } from "../api/client";
import { formatCompactCurrency, formatCurrency, Panel, StatusBadge } from "../components/ui";
import type { Product } from "../types/api";

import { useViewerRole } from "../context/RoleContext";

export function MarketplacePage() {
  const { account } = useViewerRole();
  const navigate = useNavigate();
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("ALL");
  const [stockFilter, setStockFilter] = useState("ALL");
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [startingId, setStartingId] = useState<string | null>(null);

  useEffect(() => {
    fetchProducts()
      .then((data) => {
        setProducts(data);
        setError(null);
      })
      .catch(() => setError("Unable to load marketplace catalog. Ensure backend API is running."))
      .finally(() => setLoading(false));
  }, []);

  const categories = useMemo(() => {
    const cats = Array.from(new Set(products.map((p) => p.category)));
    return ["ALL", ...cats];
  }, [products]);

  const filtered = useMemo(() => {
    return products.filter((p) => {
      const matchesCat = category === "ALL" || p.category === category;
      const matchesStock = stockFilter === "ALL" || p.stock_tier === stockFilter;
      const q = query.trim().toLowerCase();
      const matchesQuery =
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        p.description.toLowerCase().includes(q);
      return matchesCat && matchesStock && matchesQuery;
    });
  }, [products, category, stockFilter, query]);

  const comparedProducts = useMemo(
    () => products.filter((p) => compareIds.includes(p.id)),
    [products, compareIds]
  );

  function toggleCompare(id: string) {
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((item) => item !== id);
      if (prev.length >= 3) return [...prev.slice(1), id];
      return [...prev, id];
    });
  }

  async function handleQuickStart(productId: string) {
    if (!account) return navigate("/login", { state: { from: "/marketplace" } });
    try {
      setStartingId(productId);
      const session = await startNegotiation(productId, "agentic");
      navigate(`/negotiate/${session.session_id}`);
    } catch {
      setError("Failed to start negotiation session.");
    } finally {
      setStartingId(null);
    }
  }

  return (
    <div className="marketplace-page mx-auto max-w-[1440px] px-4 py-8 sm:px-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Product Marketplace</h1>
          <p className="text-sm text-muted">
            Select a hardware unit to compare specifications or launch a strategic negotiation session.
          </p>
        </div>
        <div className="text-xs text-muted font-numeric">
          Showing {filtered.length} of {products.length} SKUs
        </div>
      </div>

      <Panel className="p-3.5 flex flex-col lg:flex-row lg:items-center gap-3 justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="h-4 w-4 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search SKU, hardware name, or specifications..."
            aria-label="Search marketplace products"
            className="w-full rounded-md border border-subtle bg-canvas pl-9 pr-3 py-1.5 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                category === cat
                  ? "border-navy bg-navy text-white"
                  : "border-subtle bg-surface text-muted hover:bg-elevated hover:text-ink"
              }`}
            >
              {cat}
            </button>
          ))}
          <select
            value={stockFilter}
            onChange={(e) => setStockFilter(e.target.value)}
            aria-label="Filter by stock tier"
            className="rounded-md border border-subtle bg-surface px-2.5 py-1 text-xs font-medium text-ink focus:border-accent focus:outline-none"
          >
            <option value="ALL">All Stock</option>
            <option value="IN_STOCK">In Stock</option>
            <option value="LOW_STOCK">Low Stock</option>
            <option value="OUT_OF_STOCK">Out of Stock</option>
          </select>
        </div>
      </Panel>

      {comparedProducts.length > 0 && (
        <Panel className="p-4 border-accent/40">
          <div className="flex items-center justify-between pb-3 border-b border-subtle">
            <div className="flex items-center gap-2 text-xs font-semibold text-ink">
              <Columns2 className="h-4 w-4 text-accent" />
              <span>Side-by-Side Comparison ({comparedProducts.length}/3)</span>
            </div>
            <button
              type="button"
              onClick={() => setCompareIds([])}
              className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink"
            >
              <X className="h-3.5 w-3.5" /> Clear
            </button>
          </div>
          <div className="overflow-x-auto pt-3">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-subtle text-muted">
                  <th className="py-1.5 pr-4 font-medium">Metric / Spec</th>
                  {comparedProducts.map((p) => (
                    <th key={p.id} className="py-1.5 px-3 font-semibold text-ink">
                      {p.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-subtle">
                <tr>
                  <td className="py-2 pr-4 text-muted">List Asking Price</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="py-2 px-3 font-numeric font-semibold text-ink">
                      {formatCurrency(p.list_asking_price)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 pr-4 text-muted">Market Reference</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="py-2 px-3 font-numeric text-muted">
                      {formatCurrency(p.base_market_price)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 pr-4 text-muted">Availability</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="py-2 px-3">
                      {p.stock_tier}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 pr-4 text-muted">Demand Index</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="py-2 px-3 font-numeric">
                      {Math.round(p.demand_index * 100)}%
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 pr-4 text-muted">Primary Specs</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="py-2 px-3 text-muted">
                      {Object.entries(p.specifications)
                        .slice(0, 3)
                        .map(([k, v]) => `${k}: ${String(v)}`)
                        .join(" · ")}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {error && (
        <div className="rounded-md border border-status-danger/30 bg-red-50 px-4 py-3 text-sm text-status-danger">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-56 animate-pulse rounded-card border border-subtle bg-surface" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <Panel className="p-8 text-center text-sm text-muted">
          No catalog products matched your filters.
        </Panel>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((product) => {
            const stockTone =
              product.stock_tier === "IN_STOCK"
                ? "success"
                : product.stock_tier === "LOW_STOCK"
                ? "warning"
                : "danger";
            const selectedForCompare = compareIds.includes(product.id);
            const specEntries = Object.entries(product.specifications).slice(0, 3);

            return (
              <Panel key={product.id} className="catalog-card panel-interactive p-5 flex flex-col justify-between gap-4">
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-numeric text-[11px] font-medium text-muted">
                      {product.sku} · {product.category}
                    </span>
                    <StatusBadge tone={stockTone}>{product.stock_tier}</StatusBadge>
                  </div>

                  <div>
                    <h2 className="text-base font-semibold text-ink leading-snug">
                      {product.name}
                    </h2>
                    <p className="mt-1 text-xs text-muted line-clamp-2">{product.description}</p>
                  </div>

                  <div className="flex items-baseline justify-between border-y border-subtle py-2.5">
                    <div>
                      <span className="text-[11px] text-muted block">Asking Price</span>
                      <span className="font-numeric text-lg font-semibold text-ink">
                        {formatCompactCurrency(product.list_asking_price)}
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="text-[11px] text-muted block">Market Ref</span>
                      <span className="font-numeric text-xs font-medium text-muted">
                        {formatCompactCurrency(product.base_market_price)}
                      </span>
                    </div>
                  </div>

                  <dl className="grid grid-cols-3 gap-2 text-[11px]">
                    {specEntries.map(([key, val]) => (
                      <div key={key} className="rounded border border-subtle bg-elevated px-2 py-1">
                        <dt className="text-muted truncate">{key}</dt>
                        <dd className="font-numeric font-medium text-ink truncate">
                          {String(val)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </div>

                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => handleQuickStart(product.id)}
                    disabled={startingId === product.id || product.stock_tier === "OUT_OF_STOCK"}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-md bg-accent px-3 py-2 text-xs font-medium text-white hover:bg-accent-hover disabled:opacity-50"
                  >
                    {startingId === product.id ? "Initializing..." : "Start Negotiation"}
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleCompare(product.id)}
                    className={`rounded-md border px-2.5 py-2 text-xs font-medium transition-colors ${
                      selectedForCompare
                        ? "border-navy bg-navy text-white"
                        : "border-subtle bg-surface text-muted hover:bg-elevated hover:text-ink"
                    }`}
                  >
                    {selectedForCompare ? "Added" : "Compare"}
                  </button>
                  <Link
                    to={`/products/${product.id}`}
                    aria-label={`Inspect ${product.name}`}
                    className="rounded-md border border-subtle p-2 text-muted hover:bg-elevated hover:text-ink"
                  >
                    <ArrowUpRight className="h-4 w-4" />
                  </Link>
                </div>
              </Panel>
            );
          })}
        </div>
      )}
    </div>
  );
}
