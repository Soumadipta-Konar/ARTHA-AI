import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchPlatformAnalytics, fetchSessionAnalytics } from "../api/client";
import type { NegotiationAnalytics, PlatformAnalytics } from "../types/api";

export function AnalyticsPage() {
  const { sessionId } = useParams<{ sessionId?: string }>();
  const [platform, setPlatform] = useState<PlatformAnalytics | null>(null);
  const [sessionAnalytics, setSessionAnalytics] = useState<NegotiationAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    const requests: Promise<any>[] = [fetchPlatformAnalytics().then(setPlatform)];
    if (sessionId) {
      requests.push(fetchSessionAnalytics(sessionId).then(setSessionAnalytics));
    } else {
      setSessionAnalytics(null);
    }

    Promise.all(requests)
      .then(() => setError(null))
      .catch(() => setError("Unable to load analytics metrics."))
      .finally(() => setLoading(false));
  }, [sessionId]);

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <div className="h-80 animate-pulse rounded-card border border-subtle bg-surface" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 space-y-8">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-ink">
            {sessionAnalytics ? "Session & Platform Analytics" : "Platform Performance Analytics"}
          </h1>
          <p className="text-sm text-muted">
            Price progression, buyer behavior estimates, strategy comparisons, and RL training metrics.
          </p>
        </div>
        {sessionAnalytics && (
          <Link
            to={`/results/${sessionAnalytics.session_id}`}
            className="text-sm font-medium text-accent hover:underline"
          >
            View Post-Game XAI Report
          </Link>
        )}
      </div>

      {error && (
        <div className="rounded-card border border-status-danger/40 bg-status-danger/10 p-4 text-sm text-status-danger">
          {error}
        </div>
      )}

      {/* Session-Specific Price Progression & Buyer Estimates */}
      {sessionAnalytics && (
        <section className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-8 rounded-card border border-subtle bg-surface p-6 shadow-card">
            <h2 className="text-lg font-semibold text-ink mb-4">
              Price Progression — {sessionAnalytics.product_name}
            </h2>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={sessionAnalytics.price_progression}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis dataKey="round_number" stroke="#94a3b8" label={{ value: "Round", position: "insideBottom", offset: -4, fill: "#94a3b8" }} />
                  <YAxis stroke="#94a3b8" domain={["auto", "auto"]} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#1e293b",
                      borderColor: "#334155",
                      color: "#f8fafc",
                    }}
                  />
                  <Legend />
                  <Line type="monotone" dataKey="seller_price" name="Seller Price" stroke="#38bdf8" strokeWidth={2.5} dot={{ r: 4 }} />
                  <Line type="monotone" dataKey="buyer_offer" name="Buyer Offer" stroke="#10b981" strokeWidth={2.5} connectNulls dot={{ r: 4 }} />
                  <Line type="monotone" dataKey="nash_price" name="Nash Equilibrium" stroke="#f59e0b" strokeDasharray="5 5" strokeWidth={2} connectNulls />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="lg:col-span-4 rounded-card border border-subtle bg-surface p-6 shadow-card space-y-4">
            <h2 className="text-lg font-semibold text-ink">Buyer Behavior Estimates</h2>
            <div className="space-y-3 text-sm">
              <div className="rounded-lg bg-elevated p-3.5">
                <p className="text-xs text-muted">Estimated Willingness to Pay</p>
                <p className="text-xl font-bold text-ink">
                  ${sessionAnalytics.est_buyer_wtp?.toLocaleString() ?? "—"}
                </p>
              </div>
              <div className="rounded-lg bg-elevated p-3.5">
                <p className="text-xs text-muted">Estimated Desperation</p>
                <p className="text-xl font-bold text-accent-secondary">
                  {(sessionAnalytics.est_buyer_desperation * 100).toFixed(0)}%
                </p>
              </div>
              <div className="rounded-lg bg-elevated p-3.5">
                <p className="text-xs text-muted">Active Strategy</p>
                <p className="text-sm font-semibold text-ink uppercase">
                  {sessionAnalytics.active_strategy}
                </p>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Platform KPIs & Strategy Comparison */}
      {platform && (
        <>
          <section className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="rounded-card border border-subtle bg-surface p-5 shadow-card">
              <p className="text-xs text-muted">Total Negotiations</p>
              <p className="mt-1 text-2xl font-bold text-ink">{platform.total_sessions}</p>
            </div>
            <div className="rounded-card border border-subtle bg-surface p-5 shadow-card">
              <p className="text-xs text-muted">Transaction Success Rate</p>
              <p className="mt-1 text-2xl font-bold text-status-success">
                {(platform.transaction_success_rate * 100).toFixed(1)}%
              </p>
            </div>
            <div className="rounded-card border border-subtle bg-surface p-5 shadow-card">
              <p className="text-xs text-muted">Realized Seller Profit</p>
              <p className="mt-1 text-2xl font-bold text-accent-secondary">
                ${platform.total_realized_profit.toLocaleString()}
              </p>
            </div>
            <div className="rounded-card border border-subtle bg-surface p-5 shadow-card">
              <p className="text-xs text-muted">Avg Rounds / Session</p>
              <p className="mt-1 text-2xl font-bold text-ink">{platform.avg_rounds}</p>
            </div>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-card border border-subtle bg-surface p-6 shadow-card">
              <h2 className="text-lg font-semibold text-ink mb-4">
                Live Negotiation Strategy Comparison
              </h2>
              {platform.strategy_breakdown.length === 0 ? (
                <p className="text-sm text-muted">
                  Complete at least one negotiation session to populate live strategy benchmarks.
                </p>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={platform.strategy_breakdown}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                      <XAxis dataKey="strategy" stroke="#94a3b8" />
                      <YAxis stroke="#94a3b8" />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#1e293b",
                          borderColor: "#334155",
                          color: "#f8fafc",
                        }}
                      />
                      <Legend />
                      <Bar dataKey="avg_selling_price" name="Avg Selling Price ($)" fill="#6366f1" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="total_realized_profit" name="Realized Profit ($)" fill="#10b981" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-card border border-subtle bg-surface p-6 shadow-card space-y-4">
              <h2 className="text-lg font-semibold text-ink">
                Offline RL Training & Evaluation Runs
              </h2>
              {platform.rl_training_runs.length === 0 ? (
                <p className="text-sm text-muted">
                  No RL training metadata recorded in the database yet.
                </p>
              ) : (
                <div className="space-y-3">
                  {platform.rl_training_runs.map((run, idx) => {
                    const rlEval = run.evaluation_summary?.rl_heldout || {};
                    const rndEval = run.evaluation_summary?.random_baseline || {};
                    return (
                      <div key={idx} className="rounded-lg border border-subtle bg-elevated p-4 text-xs space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-ink">{run.run_name}</span>
                          <span className="text-accent-secondary">
                            {run.episodes} episodes • seed {run.random_seed}
                          </span>
                        </div>
                        <div className="grid grid-cols-2 gap-3 pt-1">
                          <div>
                            <p className="text-muted">Trained RL (Held-Out)</p>
                            <p className="text-ink font-semibold">
                              Avg Profit: ${rlEval.avg_profit ?? "—"} ({((rlEval.success_rate || run.success_rate) * 100).toFixed(1)}% success)
                            </p>
                          </div>
                          <div>
                            <p className="text-muted">Random Baseline</p>
                            <p className="text-muted font-medium">
                              Avg Profit: ${rndEval.avg_profit ?? "—"} ({((rndEval.success_rate || 0) * 100).toFixed(1)}% success)
                            </p>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
