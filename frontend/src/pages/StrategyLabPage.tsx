import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { FlaskConical, Play } from "lucide-react";
import { runStrategyLab } from "../api/client";
import { formatCompactCurrency, formatCurrency, Panel, StatusBadge } from "../components/ui";
import type { StrategyLabResponse, StrategyType } from "../types/api";

const ALL_STRATEGIES: StrategyType[] = [
  "fixed_price",
  "rule_based",
  "game_theory",
  "rl",
  "hybrid",
  "agentic",
];

const PERSONA_LABELS: Record<string, string> = {
  bargain_hunter: "Bargain Hunter",
  urgent_desperate: "Urgent Desperate",
  aggressive_anchorer: "Aggressive Anchorer",
  fair_analytical: "Fair Analytical",
};

export function StrategyLabPage() {
  const [selectedStrategies, setSelectedStrategies] = useState<StrategyType[]>(ALL_STRATEGIES);
  const [selectedPersonas, setSelectedPersonas] = useState<string[]>([
    "bargain_hunter",
    "urgent_desperate",
    "aggressive_anchorer",
    "fair_analytical",
  ]);
  const [episodesPerSeed, setEpisodesPerSeed] = useState<number>(12);
  const [maxRounds, setMaxRounds] = useState<number>(8);
  const [report, setReport] = useState<StrategyLabResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function executeBenchmark() {
    if (selectedStrategies.length === 0) return;
    setRunning(true);
    setError(null);
    try {
      const data = await runStrategyLab({
        strategies: selectedStrategies,
        personas: selectedPersonas,
        episodes_per_seed: episodesPerSeed,
        seeds: [101, 202],
        max_rounds: maxRounds,
      });
      setReport(data);
    } catch {
      setError("Failed to run Strategy Lab benchmark.");
    } finally {
      setRunning(false);
    }
  }

  useEffect(() => {
    executeBenchmark();
  }, []);

  function toggleStrategy(strat: StrategyType) {
    setSelectedStrategies((prev) =>
      prev.includes(strat)
        ? prev.length > 1
          ? prev.filter((s) => s !== strat)
          : prev
        : [...prev, strat]
    );
  }

  function togglePersona(persona: string) {
    setSelectedPersonas((prev) =>
      prev.includes(persona)
        ? prev.length > 1
          ? prev.filter((p) => p !== persona)
          : prev
        : [...prev, persona]
    );
  }

  const chartData = (report?.strategies || []).map((s) => ({
    strategy: s.strategy,
    avgProfit: s.avg_seller_profit,
    successPct: Math.round(s.transaction_success_rate * 100),
    avgRounds: s.avg_rounds,
  }));

  return (
    <div className="strategy-page mx-auto max-w-[1440px] px-4 py-6 sm:px-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Strategy Lab</h1>
          <p className="text-sm text-muted">
            Controlled multi-seed experimental harness comparing ARTHA AI negotiation policies.
          </p>
        </div>
        <StatusBadge tone="blue">
          <FlaskConical className="h-3.5 w-3.5" />
          Simulated Controlled Benchmark (Real Backend Engine)
        </StatusBadge>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <Panel className="lg:col-span-4 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-ink border-b border-subtle pb-2">
            Experiment Configuration
          </h2>

          <div className="space-y-2">
            <p className="text-xs font-medium text-ink">Seller Strategies</p>
            <div className="flex flex-wrap gap-1.5">
              {ALL_STRATEGIES.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => toggleStrategy(s)}
                  className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                    selectedStrategies.includes(s)
                      ? "border-navy bg-navy text-white"
                      : "border-subtle bg-surface text-muted hover:bg-elevated"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-medium text-ink">Simulated Buyer Personas</p>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(PERSONA_LABELS).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => togglePersona(key)}
                  className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                    selectedPersonas.includes(key)
                      ? "border-accent bg-accent-soft text-accent"
                      : "border-subtle bg-surface text-muted hover:bg-elevated"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <label htmlFor="lab-episodes" className="text-muted block mb-1">
                Episodes / Seed
              </label>
              <input
                id="lab-episodes"
                type="number"
                min={4}
                max={40}
                value={episodesPerSeed}
                onChange={(e) => setEpisodesPerSeed(Math.max(4, Math.min(40, Number(e.target.value) || 8)))}
                className="w-full rounded-md border border-subtle bg-canvas px-2.5 py-1.5 font-numeric text-ink"
              />
            </div>
            <div>
              <label htmlFor="lab-rounds" className="text-muted block mb-1">
                Max Rounds
              </label>
              <input
                id="lab-rounds"
                type="number"
                min={4}
                max={12}
                value={maxRounds}
                onChange={(e) => setMaxRounds(Math.max(4, Math.min(12, Number(e.target.value) || 8)))}
                className="w-full rounded-md border border-subtle bg-canvas px-2.5 py-1.5 font-numeric text-ink"
              />
            </div>
          </div>

          {error && <p className="text-xs text-status-danger">{error}</p>}

          <button
            type="button"
            onClick={executeBenchmark}
            disabled={running}
            className="w-full inline-flex items-center justify-center gap-2 rounded-md bg-accent px-4 py-2 text-xs font-medium text-white hover:bg-accent-hover disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {running ? "Running Simulations..." : "Run Controlled Benchmark"}
          </button>
        </Panel>

        <div className="lg:col-span-8 space-y-4">
          <Panel className="p-5">
            <div className="flex items-center justify-between pb-3">
              <h2 className="text-sm font-semibold text-ink">
                Measured Profit (₹) & Agreement Rate (%)
              </h2>
              {report && (
                <span className="font-numeric text-[11px] text-muted">
                  Seeds [{report.seeds.join(", ")}] · {report.episodes_per_seed} ep/seed · RL Trained:{" "}
                  {report.rl_policy_trained ? "Yes" : "No"}
                </span>
              )}
            </div>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="strategy" tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis yAxisId="left" width={90} tickFormatter={formatCompactCurrency} tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11, fill: "#64748B" }} />
                  <Tooltip formatter={(value, _name, item) => item.dataKey === "avgProfit" ? formatCurrency(Number(value)) : value + "%"} />
                  <Legend />
                  <Bar yAxisId="left" dataKey="avgProfit" name="Avg Profit (₹)" fill="#0F172A" radius={[4, 4, 0, 0]} />
                  <Bar yAxisId="right" dataKey="successPct" name="Agreement (%)" fill="#2563EB" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Panel>

          <Panel className="p-5 overflow-x-auto">
            <h2 className="text-sm font-semibold text-ink pb-3">Benchmark Results Table</h2>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-subtle text-muted">
                <tr>
                  <th className="py-2 pr-3 font-medium">Strategy</th>
                  <th className="py-2 px-2 font-medium">Episodes</th>
                  <th className="py-2 px-2 font-medium">Agreement</th>
                  <th className="py-2 px-2 font-medium">Avg Profit</th>
                  <th className="py-2 px-2 font-medium">Avg Rounds</th>
                  <th className="py-2 px-2 font-medium">Violations</th>
                  <th className="py-2 pl-2 font-medium">Avg Turn Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-subtle">
                {(report?.strategies || []).map((row) => (
                  <tr key={row.strategy}>
                    <td className="py-2 pr-3 font-semibold text-ink">{row.strategy}</td>
                    <td className="py-2 px-2 font-numeric">{row.total_episodes}</td>
                    <td className="py-2 px-2 font-numeric">
                      {(row.transaction_success_rate * 100).toFixed(1)}%
                    </td>
                    <td className="py-2 px-2 font-numeric font-medium text-ink">
                      {formatCurrency(row.avg_seller_profit)}
                    </td>
                    <td className="py-2 px-2 font-numeric">{row.avg_rounds.toFixed(2)}</td>
                    <td className="py-2 px-2 font-numeric text-status-success">
                      {row.policy_violations}
                    </td>
                    <td className="py-2 pl-2 font-numeric text-muted">
                      {row.avg_turn_latency_ms.toFixed(3)} ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        </div>
      </div>
    </div>
  );
}
