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
import { fetchPlatformAnalytics, fetchSessionAnalytics, fetchSessions } from "../api/client";
import { formatCompactCurrency, formatCurrency, MetricTile, Panel, StatusBadge } from "../components/ui";
import { useViewerRole } from "../context/RoleContext";
import type {
  NegotiationAnalytics,
  NegotiationSession,
  PlatformAnalytics,
} from "../types/api";

export function AnalyticsPage() {
  const { sessionId } = useParams<{ sessionId?: string }>();
  const { role } = useViewerRole();

  const [platform, setPlatform] = useState<PlatformAnalytics | null>(null);
  const [sessions, setSessions] = useState<NegotiationSession[]>([]);
  const [sessionAnalytics, setSessionAnalytics] = useState<NegotiationAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    const requests: Promise<any>[] = [
      fetchPlatformAnalytics().then(setPlatform),
      fetchSessions(25).then(setSessions).catch(() => setSessions([])),
    ];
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
      <div className="mx-auto max-w-[1440px] px-4 py-8 sm:px-6">
        <div className="h-80 animate-pulse rounded-card border border-subtle bg-surface" />
      </div>
    );
  }

  if (error || !platform) {
    return (
      <div className="mx-auto max-w-[1440px] px-4 py-8 sm:px-6">
        <p className="text-sm text-status-danger">{error || "Analytics unavailable."}</p>
      </div>
    );
  }

  const rlRuns = platform.rl_training_runs || [];

  return (
    <div className="mx-auto max-w-[1440px] px-4 py-8 sm:px-6 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">History & Analytics</h1>
          <p className="text-sm text-muted">
            Live database negotiation outcomes, offer progression curves, and offline RL policy runs.
          </p>
        </div>
        <Link
          to="/developer/strategy-lab"
          className="rounded-md border border-subtle bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-elevated"
        >
          Open Strategy Lab Benchmarks →
        </Link>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricTile label="Total Sessions" value={platform.total_sessions} />
        <MetricTile
          label="Agreement Rate"
          value={`${(platform.transaction_success_rate * 100).toFixed(1)}%`}
        />
        <MetricTile label="Avg Agreed Price" value={formatCurrency(platform.avg_selling_price)} />
        <MetricTile label="Avg Negotiation Rounds" value={platform.avg_rounds.toFixed(1)} />
      </div>

      {sessionAnalytics && (
        <Panel className="p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-subtle pb-3">
            <div>
              <h2 className="text-base font-semibold text-ink">
                Offer Progression — {sessionAnalytics.product_name}
              </h2>
              <p className="text-xs text-muted">
                Strategy: {sessionAnalytics.active_strategy} · Status: {sessionAnalytics.status}
              </p>
            </div>
            <Link
              to={`/developer/results/${sessionAnalytics.session_id}`}
              className="text-xs font-medium text-accent hover:underline"
            >
              Open Post-Negotiation Debrief →
            </Link>
          </div>

          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={sessionAnalytics.price_progression}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="round_number" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis width={90} tickFormatter={formatCompactCurrency} tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(value) => formatCurrency(Number(value))} />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="seller_price"
                  name="Seller Quote (₹)"
                  stroke="#0F172A"
                  strokeWidth={2}
                />
                <Line
                  type="monotone"
                  dataKey="buyer_offer"
                  name="Buyer Offer (₹)"
                  stroke="#2563EB"
                  strokeWidth={2}
                  connectNulls
                />
                {role === "developer" && (
                  <Line
                    type="monotone"
                    dataKey="nash_price"
                    name="Nash Reference (₹)"
                    stroke="#059669"
                    strokeDasharray="4 4"
                    connectNulls
                  />
                )}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Panel className="lg:col-span-6 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-ink">
            Recorded Strategy Outcomes (Database Sessions)
          </h2>
          {platform.strategy_breakdown.length === 0 ? (
            <p className="text-xs text-muted py-12 text-center">
              Run negotiation sessions in the Arena to populate live strategy comparison metrics.
            </p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={platform.strategy_breakdown}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="strategy" tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis width={90} tickFormatter={formatCompactCurrency} tick={{ fontSize: 11, fill: "#64748B" }} />
                  <Tooltip formatter={(value) => formatCurrency(Number(value))} />
                  <Legend />
                  <Bar
                    dataKey="avg_selling_price"
                    name="Avg Agreed Price (₹)"
                    fill="#0F172A"
                    radius={[4, 4, 0, 0]}
                  />
                  <Bar
                    dataKey="sessions_count"
                    name="Sessions"
                    fill="#2563EB"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>

        <Panel className="lg:col-span-6 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">RL Policy Training Runs</h2>
            <StatusBadge tone="neutral">Offline Q-Learning</StatusBadge>
          </div>
          {rlRuns.length === 0 ? (
            <p className="text-xs text-muted py-12 text-center">No RL training runs recorded yet.</p>
          ) : (
            <div className="space-y-2 text-xs">
              {rlRuns.map((run: any, idx: number) => (
                <div
                  key={idx}
                  className="rounded-md border border-subtle bg-elevated p-3 flex flex-wrap justify-between gap-2"
                >
                  <div>
                    <p className="font-semibold text-ink">{run.run_name}</p>
                    <p className="text-[11px] text-muted">
                      {run.algorithm} · {run.episodes} episodes · seed {run.random_seed}
                    </p>
                  </div>
                  <div className="text-right font-numeric">
                    <p className="font-semibold text-ink">
                      Success {(Number(run.success_rate || 0) * 100).toFixed(1)}%
                    </p>
                    <p className="text-[11px] text-muted">
                      Reward {Number(run.final_avg_reward || 0).toFixed(3)}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <Panel className="p-5 overflow-x-auto space-y-3">
        <h2 className="text-sm font-semibold text-ink">Negotiation Session History</h2>
        {sessions.length === 0 ? (
          <p className="text-xs text-muted">No sessions recorded yet.</p>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-subtle text-muted">
              <tr>
                <th className="py-2 pr-3 font-medium">Product</th>
                <th className="py-2 px-2 font-medium">Strategy</th>
                <th className="py-2 px-2 font-medium">Status</th>
                <th className="py-2 px-2 font-medium">Rounds</th>
                <th className="py-2 px-2 font-medium">Ask</th>
                <th className="py-2 px-2 font-medium">Current / Agreed</th>
                <th className="py-2 pl-2 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-subtle">
              {sessions.map((s) => (
                <tr key={s.session_id}>
                  <td className="py-2 pr-3 font-medium text-ink">
                    {s.product_name}{" "}
                    <span className="font-numeric text-muted">({s.product_sku})</span>
                  </td>
                  <td className="py-2 px-2">{s.active_strategy}</td>
                  <td className="py-2 px-2">
                    <StatusBadge
                      tone={
                        s.status === "ACCEPTED"
                          ? "success"
                          : s.status === "FAILED"
                          ? "danger"
                          : "blue"
                      }
                    >
                      {s.status}
                    </StatusBadge>
                  </td>
                  <td className="py-2 px-2 font-numeric">
                    {s.current_round}/{s.max_rounds}
                  </td>
                  <td className="py-2 px-2 font-numeric">{formatCurrency(s.initial_asking_price)}</td>
                  <td className="py-2 px-2 font-numeric font-medium text-ink">
                    {formatCurrency(s.agreed_price ?? s.current_seller_price)}
                  </td>
                  <td className="py-2 pl-2 text-right space-x-2">
                    <Link
                      to={`/negotiate/${s.session_id}`}
                      className="text-accent hover:underline"
                    >
                      Arena
                    </Link>
                    <Link
                      to={`/developer/results/${s.session_id}`}
                      className="text-ink hover:underline"
                    >
                      Debrief
                    </Link>
                    <Link
                      to={`/developer/analytics/${s.session_id}`}
                      className="text-muted hover:text-ink"
                    >
                      Chart
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
