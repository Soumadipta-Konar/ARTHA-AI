import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, History } from "lucide-react";
import { fetchSessions } from "../api/client";
import { formatCurrency, Panel, StatusBadge } from "../components/ui";
import type { NegotiationSession } from "../types/api";

export function BuyerHistoryPage() {
  const [sessions, setSessions] = useState<NegotiationSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchSessions(50)
      .then((data) => {
        setSessions(data || []);
        setError(null);
      })
      .catch(() => setError("Unable to load your negotiation history."))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">My Negotiations</h1>
          <p className="text-sm text-muted">
            Your personal negotiation history and transaction outcomes.
          </p>
        </div>
        <Link
          to="/marketplace"
          className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3.5 py-2 text-xs font-medium text-white hover:bg-accent-hover"
        >
          Browse Marketplace <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {error && (
        <div className="rounded-md border border-status-danger/30 bg-red-50 px-4 py-3 text-sm text-status-danger">
          {error}
        </div>
      )}

      <Panel className="overflow-x-auto p-5">
        {loading ? (
          <div className="h-40 animate-pulse rounded-md bg-elevated" />
        ) : sessions.length === 0 ? (
          <div className="py-10 text-center space-y-2 text-sm text-muted">
            <History className="mx-auto h-6 w-6 opacity-60" />
            <p>You have not started any negotiations yet.</p>
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-subtle text-muted">
              <tr>
                <th className="py-2 pr-3 font-medium">Product</th>
                <th className="py-2 px-2 font-medium">Status</th>
                <th className="py-2 px-2 font-medium">Rounds</th>
                <th className="py-2 px-2 font-medium">Asking Price</th>
                <th className="py-2 px-2 font-medium">Current / Agreed</th>
                <th className="py-2 pl-2 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-subtle">
              {sessions.map((s) => (
                <tr key={s.session_id}>
                  <td className="py-2.5 pr-3 font-medium text-ink">
                    {s.product_name}{" "}
                    <span className="font-numeric text-muted">({s.product_sku})</span>
                  </td>
                  <td className="py-2.5 px-2">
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
                  <td className="py-2.5 px-2 font-numeric">
                    {s.current_round} / {s.max_rounds}
                  </td>
                  <td className="py-2.5 px-2 font-numeric">
                    {formatCurrency(s.initial_asking_price)}
                  </td>
                  <td className="py-2.5 px-2 font-numeric font-medium text-ink">
                    {formatCurrency(s.agreed_price ?? s.current_seller_price)}
                  </td>
                  <td className="py-2.5 pl-2 text-right space-x-3">
                    <Link
                      to={`/negotiate/${s.session_id}`}
                      className="text-accent hover:underline"
                    >
                      {s.status === "ACTIVE" ? "Continue" : "View Thread"}
                    </Link>
                    <Link
                      to={`/results/${s.session_id}`}
                      className="text-ink hover:underline"
                    >
                      Outcome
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
