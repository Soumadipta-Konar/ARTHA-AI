import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, Search, SlidersHorizontal } from "lucide-react";
import { fetchProducts, startNegotiation } from "../api/client";
import type { Product } from "../types/api";

export function MarketplacePage() {
  const navigate = useNavigate();
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("ALL");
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
      const q = query.trim().toLowerCase();
      const matchesQuery =
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        p.description.toLowerCase().includes(q);
      return matchesCat && matchesQuery;
    });
  }, [products, category, query]);

  async function handleQuickStart(productId: string) {
    try {
      setStartingId(productId);
      const session = await startNegotiation(productId, "hybrid");
      navigate(`/negotiate/${session.session_id}`);
    } catch {
      setError("Failed to start negotiation session for this product.");
    } finally {
      setStartingId(null);
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-ink">Hardware Marketplace</h1>
          <p className="mt-1 text-sm text-muted">
            Select an item to inspect specifications or open a live negotiation session.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search SKU or item..."
              className="rounded-lg border border-subtle bg-surface pl-9 pr-3 py-2 text-sm text-ink placeholder:text-muted focus:border-accent focus:outline-none"
            />
          </div>

          <div className="inline-flex items-center gap-2 rounded-lg border border-subtle bg-surface px-3 py-2">
            <SlidersHorizontal className="h-4 w-4 text-muted" />
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              aria-label="Filter by category"
              className="bg-transparent text-sm text-ink focus:outline-none"
            >
              {categories.map((cat) => (
                <option key={cat} value={cat} className="bg-surface text-ink">
                  {cat}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-card border border-status-danger/40 bg-status-danger/10 p-4 text-sm text-status-danger">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div
              key={i}
              className="h-64 animate-pulse rounded-card border border-subtle bg-surface"
            />
          ))}
        </div>
      ) : (
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((product) => {
            const stockBadge =
              product.stock_tier === "LOW_STOCK"
                ? "border-status-warning/40 bg-status-warning/10 text-status-warning"
                : product.stock_tier === "OUT_OF_STOCK"
                  ? "border-status-danger/40 bg-status-danger/10 text-status-danger"
                  : "border-status-success/40 bg-status-success/10 text-status-success";

            return (
              <article
                key={product.id}
                className="flex flex-col justify-between rounded-card border border-subtle bg-surface p-6 shadow-card transition hover:border-accent/50"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-mono text-accent-secondary">
                      {product.sku}
                    </span>
                    <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${stockBadge}`}>
                      {product.stock_tier.replace("_", " ")}
                    </span>
                  </div>

                  <div>
                    <p className="text-xs text-muted">{product.category}</p>
                    <h2 className="mt-0.5 text-lg font-semibold text-ink">{product.name}</h2>
                  </div>

                  <p className="text-sm text-muted line-clamp-3">{product.description}</p>
                </div>

                <div className="mt-6 pt-4 border-t border-subtle space-y-4">
                  <div className="flex items-baseline justify-between">
                    <div>
                      <span className="text-xs text-muted block">Seller Asking</span>
                      <span className="text-xl font-bold text-ink">
                        ${product.list_asking_price.toLocaleString()}
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="text-xs text-muted block">Est. Market</span>
                      <span className="text-sm font-medium text-muted">
                        ${product.base_market_price.toLocaleString()}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <Link
                      to={`/products/${product.id}`}
                      className="flex-1 rounded-lg border border-subtle bg-elevated px-3 py-2 text-center text-sm font-medium text-ink transition hover:border-accent/50"
                    >
                      Specs
                    </Link>
                    <button
                      type="button"
                      disabled={product.stock_tier === "OUT_OF_STOCK" || startingId === product.id}
                      onClick={() => handleQuickStart(product.id)}
                      className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-accent px-3 py-2 text-sm font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
                    >
                      {startingId === product.id ? "Opening..." : "Negotiate"}
                      <ArrowUpRight className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
