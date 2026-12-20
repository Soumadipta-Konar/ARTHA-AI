import { useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Cpu, Lock, ShieldCheck } from "lucide-react";
import {
  fetchObservatoryTopology,
  fetchSessions,
  fetchSessionTrace,
} from "../api/client";
import { Panel, StatusBadge } from "../components/ui";
import { useViewerRole } from "../context/RoleContext";
import type {
  NegotiationSession,
  ObservatoryTopologyResponse,
  RoleFilteredTraceResponse,
} from "../types/api";

const FLOW_PATH = [
  "start", "session_memory_loader", "intent_risk_classifier", "supervisor",
  "execute_planned_tools", "evidence_sufficiency", "strategy_evaluation", "finalize",
];

const NODE_POSITIONS: Record<string, { x: number; y: number }> = {
  start: { x: 20, y: 150 },
  session_memory_loader: { x: 200, y: 150 },
  intent_risk_classifier: { x: 390, y: 150 },
  supervisor: { x: 590, y: 150 },
  execute_planned_tools: { x: 590, y: 20 },
  evidence_sufficiency: { x: 800, y: 20 },
  strategy_evaluation: { x: 800, y: 150 },
  finalize: { x: 1010, y: 150 },
};

export function ObservatoryPage() {
  const { role, account } = useViewerRole();
  const [topology, setTopology] = useState<ObservatoryTopologyResponse | null>(null);
  const [sessions, setSessions] = useState<NegotiationSession[]>([]);
  const [selectedSessionId, setSelectedSessionId] = useState<string>("");
  const [trace, setTrace] = useState<RoleFilteredTraceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [sweep, setSweep] = useState(0);

  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const t = setInterval(() => setSweep((s) => (s + 1) % FLOW_PATH.length), 1100);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    Promise.all([
      fetchObservatoryTopology().then(setTopology),
      account && fetchSessions(20).then((list) => {
        setSessions(list);
        if (list.length > 0) setSelectedSessionId(list[0].session_id);
        }).catch(() => setSessions([])),
    ]).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedSessionId) return;
    fetchSessionTrace(selectedSessionId, role)
      .then(setTrace)
      .catch(() => setTrace(null));
  }, [selectedSessionId, role]);

  const flowNodes: Node[] = useMemo(() => {
    if (!topology) return [];
    const activeTools: string[] = trace?.decision_trace?.selected_tools || [];
    return topology.nodes.map((n, idx) => {
      const pos = NODE_POSITIONS[n.id] || { x: idx * 170, y: 120 };
      const highlight =
        n.id === "finalize" ||
        (n.id === "execute_planned_tools" && activeTools.length > 0) ||
        n.id === "supervisor";
      const active = FLOW_PATH[sweep] === n.id;
      return {
        id: n.id,
        position: pos,
        className: `rf-node ${active ? "rf-node-active" : ""}`,
        data: {
          label: `${n.label}\n(${n.kind})`,
        },
        style: {
          background: active ? "#DBEAFE" : highlight ? "#EFF6FF" : "#FFFFFF",
          color: "#0F172A",
          border: active || highlight ? "1.5px solid #2563EB" : "1px solid #CBD5E1",
          borderRadius: "8px",
          fontSize: "11px",
          fontWeight: 600,
          padding: "8px 10px",
          width: 150,
          textAlign: "center",
          whiteSpace: "pre-line",
        },
      };
    });
  }, [topology, trace, sweep]);

  const flowEdges: Edge[] = useMemo(() => {
    if (!topology) return [];
    return topology.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.label,
      animated: true,
      style: {
        stroke: e.conditional || FLOW_PATH[sweep] === e.source ? "#2563EB" : "#94A3B8",
        strokeWidth: FLOW_PATH[sweep] === e.source ? 3 : 1.5,
      },
      labelStyle: { fontSize: 10, fill: "#64748B" },
    }));
  }, [topology, sweep]);

  const devTrace = trace?.decision_trace;

  return (
    <div className="observatory-page mx-auto max-w-[1440px] px-4 py-6 sm:px-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Agent Observatory</h1>
          <p className="text-sm text-muted">
            Live LangGraph multi-agent routing topology and execution trace inspector.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="obs-session" className="text-xs text-muted">
            Session:
          </label>
          <select
            id="obs-session"
            value={selectedSessionId}
            onChange={(e) => setSelectedSessionId(e.target.value)}
            className="rounded-md border border-subtle bg-surface px-3 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
          >
            {sessions.length === 0 ? (
              <option value="">No recorded sessions yet</option>
            ) : (
              sessions.map((s) => (
                <option key={s.session_id} value={s.session_id}>
                  {s.product_sku} · {s.active_strategy} · {s.status} ({s.current_round}r)
                </option>
              ))
            )}
          </select>
        </div>
      </div>

      <Panel className="overflow-hidden">
        <div className="border-b border-subtle bg-elevated px-4 py-2.5 flex items-center justify-between text-xs">
          <span className="font-semibold text-ink inline-flex items-center gap-1.5">
            <Cpu className="h-3.5 w-3.5 text-accent" />
            LangGraph Conditional Workflow (`{topology?.orchestrator || "langgraph_supervisor"}`)
          </span>
          <span className="text-muted">Blue animated edges indicate conditional branches</span>
        </div>
        <div className="h-[340px] w-full bg-canvas">
          {!loading && flowNodes.length > 0 && (
            <ReactFlow
              nodes={flowNodes}
              edges={flowEdges}
              style={{ backgroundColor: "#F8FAFC" }}
              fitView
              fitViewOptions={{ padding: 0.18 }}
              proOptions={{ hideAttribution: true }}
            >
              <Background color="#CBD5E1" gap={20} />
              <Controls showInteractive={false} />
            </ReactFlow>
          )}
        </div>
      </Panel>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Panel className="p-4 space-y-3 text-xs">
          <div className="flex items-center justify-between border-b border-subtle pb-2">
            <span className="font-semibold text-ink inline-flex items-center gap-1.5">
              {role === "buyer" ? (
                <Lock className="h-3.5 w-3.5 text-navy" />
              ) : (
                <ShieldCheck className="h-3.5 w-3.5 text-accent" />
              )}
              Execution Telemetry ({role === "developer" ? "Developer View" : "Buyer Safe View"})
            </span>
            <StatusBadge tone={trace?.was_overridden ? "warning" : "success"}>
              {trace?.was_overridden ? "Guardrail Clamped" : "Policy Verified"}
            </StatusBadge>
          </div>

          {!trace ? (
            <p className="text-muted">
              Start a negotiation in the Arena to inspect live execution traces here.
            </p>
          ) : role === "buyer" ? (
            <div className="space-y-2">
              <p className="text-muted">
                Developer accounts can inspect internal tool events and latency.
              </p>
              <dl className="grid grid-cols-2 gap-2 pt-2">
                <div className="rounded border border-subtle bg-elevated p-2.5">
                  <dt className="text-muted">Strategy</dt>
                  <dd className="font-medium text-ink">{trace.active_strategy}</dd>
                </div>
                <div className="rounded border border-subtle bg-elevated p-2.5">
                  <dt className="text-muted">RAG Evidence Cited</dt>
                  <dd className="font-numeric font-medium text-ink">{trace.rag_chunks_count ?? 0}</dd>
                </div>
              </dl>
            </div>
          ) : (
            <dl className="space-y-2">
              <div className="flex justify-between border-b border-subtle pb-1">
                <dt className="text-muted">Detected Intent</dt>
                <dd className="font-numeric text-ink">{devTrace?.intent || "—"}</dd>
              </div>
              <div className="flex justify-between border-b border-subtle pb-1">
                <dt className="text-muted">Selected Tools</dt>
                <dd className="font-numeric text-ink">
                  {(devTrace?.selected_tools || []).join(", ") || "—"}
                </dd>
              </div>
              <div className="flex justify-between border-b border-subtle pb-1">
                <dt className="text-muted">Skipped Tools</dt>
                <dd className="font-numeric text-muted">
                  {(devTrace?.skipped_tools || []).join(", ") || "none"}
                </dd>
              </div>
              <div className="flex justify-between border-b border-subtle pb-1">
                <dt className="text-muted">LLM Provider / Model</dt>
                <dd className="font-numeric text-ink">
                  {devTrace?.llm_provider || "fallback"} · {devTrace?.llm_model || "template"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted">Turn Latency / Tokens</dt>
                <dd className="font-numeric text-ink">
                  {devTrace?.latency_ms ?? 0}ms · {devTrace?.llm_total_tokens ?? "n/a"} tokens
                </dd>
              </div>
            </dl>
          )}
        </Panel>

        <Panel className="p-4 space-y-3 text-xs">
          <div className="border-b border-subtle pb-2 font-semibold text-ink">
            Node Roster & Tool Contracts
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {(topology?.nodes || []).map((n) => (
              <div key={n.id} className="rounded border border-subtle bg-elevated p-2.5 space-y-0.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-ink">{n.label}</span>
                  <span className="font-numeric text-[10px] text-accent">{n.kind}</span>
                </div>
                <p className="text-[11px] text-muted">{n.description}</p>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
