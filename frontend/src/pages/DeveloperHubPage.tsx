import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Cpu,
  Eye,
  FlaskConical,
  GitBranch,
} from "lucide-react";
import { fetchHealthDetails } from "../api/client";
import { AgentTopologyMap } from "../components/AgentTopologyMap";
import { MetricTile, Panel, StatusBadge } from "../components/ui";
import { useViewerRole } from "../context/RoleContext";
import type { HealthStatus } from "../types/api";

export function DeveloperHubPage() {
  const { setWorkspaceView } = useViewerRole();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchHealthDetails()
      .then((data) => {
        setHealth(data);
        setError(null);
      })
      .catch(() => setError("Unable to load developer diagnostics."));
  }, []);

  const tools = [
    {
      title: "Agent Observatory",
      description: "Inspect LangGraph routing topology, tool execution events, and latency traces.",
      to: "/developer/observatory",
      icon: Cpu,
    },
    {
      title: "Knowledge Graph Explorer",
      description: "Inspect Neo4j AuraDB / local snapshot entities, relationships, and provenance.",
      to: "/developer/graph",
      icon: GitBranch,
    },
    {
      title: "Strategy Lab",
      description: "Run controlled multi-seed benchmarks comparing pricing strategies and personas.",
      to: "/developer/strategy-lab",
      icon: FlaskConical,
    },
    {
      title: "Analytics & RL Diagnostics",
      description: "Review global session outcomes, profit breakdowns, and offline RL training runs.",
      to: "/developer/analytics",
      icon: BarChart3,
    },
  ];

  return (
    <div className="mx-auto max-w-[1440px] px-4 py-8 sm:px-6 space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <StatusBadge tone="blue">Verified Developer Workspace</StatusBadge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink">
            Developer Console
          </h1>
          <p className="text-sm text-muted">
            Protected diagnostics, observability, strategy benchmarking, and graph tooling.
          </p>
        </div>
        <Link
          to="/marketplace"
          onClick={() => setWorkspaceView("buyer")}
          className="inline-flex items-center gap-1.5 rounded-md border border-subtle bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-elevated"
        >
          <Eye className="h-3.5 w-3.5" />
          Preview Buyer Workspace
        </Link>
      </div>

      {error && (
        <div className="rounded-md border border-status-danger/30 bg-red-50 px-4 py-3 text-sm text-status-danger">
          {error}
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricTile
          label="Database Dialect"
          value={health?.database_dialect || "—"}
          hint={health?.database_connected ? "Connected" : "Checking"}
        />
        <MetricTile
          label="Indexed RAG Chunks"
          value={health?.rag_chunks_count ?? "—"}
          hint="Vector + sparse chunks"
        />
        <MetricTile
          label="RL Policy"
          value={health?.rl_policy_trained ? "Trained" : health ? "Untrained" : "—"}
          hint="Active inference policy"
        />
        <MetricTile
          label="Knowledge Graph"
          value={health?.neo4j_connected ? "Neo4j Live" : health?.graph_backend || "—"}
          hint={health?.active_llm_providers?.join(" → ") || "Deterministic fallback"}
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {tools.map((tool) => {
          const Icon = tool.icon;
          return (
            <Panel key={tool.to} interactive className="p-5 flex flex-col justify-between gap-4">
              <div className="space-y-2">
                <div className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-subtle bg-elevated text-accent">
                  <Icon className="h-4 w-4" />
                </div>
                <h2 className="text-sm font-semibold text-ink">{tool.title}</h2>
                <p className="text-xs text-muted leading-relaxed">{tool.description}</p>
              </div>
              <Link
                to={tool.to}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-accent hover:text-accent-hover"
              >
                Open <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Panel>
          );
        })}
      </div>

      <Panel className="p-5 space-y-3 text-xs">
        <div className="flex items-center gap-2 font-semibold text-ink border-b border-subtle pb-2">
          <Activity className="h-4 w-4 text-accent" />
          <span>System Health Details</span>
        </div>
        <dl className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div>
            <dt className="text-muted">Status</dt>
            <dd className="font-numeric font-medium text-ink">{health?.status || "—"}</dd>
          </div>
          <div>
            <dt className="text-muted">Catalog Products</dt>
            <dd className="font-numeric font-medium text-ink">{health?.products_count ?? "—"}</dd>
          </div>
          <div>
            <dt className="text-muted">LLM Offline Mode</dt>
            <dd className="font-numeric font-medium text-ink">
              {health ? (health.llm_offline_mode ? "Enabled" : "Disabled") : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-muted">Active LLM Providers</dt>
            <dd className="font-numeric font-medium text-ink">
              {health?.active_llm_providers?.length
                ? health.active_llm_providers.join(", ")
                : "none"}
            </dd>
          </div>
        </dl>
      </Panel>

      <AgentTopologyMap />
    </div>
  );
}
