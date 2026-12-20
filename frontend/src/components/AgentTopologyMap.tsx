import { useEffect, useMemo, useState } from "react";
import { prefersReducedMotion, LiveBar } from "../animations/motion";
import { Panel } from "./ui";

type Status = "ok" | "warn" | "crit";
interface N { id: string; label: string; x: number; y: number; r: number }

const NODES: N[] = [
  { id: "memory", label: "Memory", x: 70, y: 70, r: 20 },
  { id: "intent", label: "Intent", x: 70, y: 250, r: 20 },
  { id: "supervisor", label: "Supervisor", x: 255, y: 160, r: 30 },
  { id: "graphrag", label: "GraphRAG", x: 440, y: 62, r: 22 },
  { id: "market", label: "Market", x: 440, y: 262, r: 22 },
  { id: "strategy", label: "Nash + RL", x: 455, y: 160, r: 26 },
  { id: "validator", label: "Validator", x: 635, y: 105, r: 24 },
  { id: "composer", label: "Composer", x: 655, y: 235, r: 22 },
];
const EDGES: [string, string][] = [
  ["memory", "supervisor"], ["intent", "supervisor"], ["intent", "memory"],
  ["supervisor", "graphrag"], ["supervisor", "market"], ["supervisor", "strategy"],
  ["graphrag", "strategy"], ["market", "strategy"], ["strategy", "validator"], ["validator", "composer"],
];
const COLOR: Record<Status, string> = { ok: "#2563EB", warn: "#D97706", crit: "#DC2626" };
const LABEL: Record<Status, string> = { ok: "Healthy", warn: "Warning", crit: "Clamped" };
const EVENTS: Record<string, string> = {
  validator: "floor-price clamp applied",
  graphrag: "evidence retry (low confidence)",
  market: "competitor feed latency",
  strategy: "RL state coverage fallback",
  composer: "LLM price audit re-run",
  memory: "consent filter dropped a hypothesis",
  intent: "injection pattern neutralised",
  supervisor: "iteration cap reached",
};
const node = (id: string) => NODES.find((n) => n.id === id)!;

/** Animated agent topology inspired by the reference: pulsing status nodes, packets flowing on links, live side metrics. */
export function AgentTopologyMap() {
  const [status, setStatus] = useState<Record<string, Status>>({});
  const [hover, setHover] = useState<string | null>(null);
  const [log, setLog] = useState<string[]>(["pipeline online · 8 agents discovered"]);
  const [flow, setFlow] = useState({ msg: 62, thr: 48, lat: 31 });

  useEffect(() => {
    if (prefersReducedMotion()) return;
    const id = setInterval(() => {
      setFlow((f) => ({
        msg: clamp(f.msg + (Math.random() - 0.5) * 18, 25, 96),
        thr: clamp(f.thr + (Math.random() - 0.5) * 16, 20, 92),
        lat: clamp(f.lat + (Math.random() - 0.5) * 14, 12, 70),
      }));
      setStatus((prev) => {
        const next: Record<string, Status> = {};
        for (const [k, v] of Object.entries(prev)) if (Math.random() > 0.45) next[k] = v; // recover
        if (Math.random() < 0.55) {
          const cand = NODES.filter((n) => n.id !== "supervisor");
          const pick = cand[Math.floor(Math.random() * cand.length)];
          const s: Status = pick.id === "validator" && Math.random() < 0.5 ? "crit" : "warn";
          next[pick.id] = s;
          setLog((l) => [`${pick.label.toLowerCase()} · ${EVENTS[pick.id]}`, ...l].slice(0, 4));
        }
        return next;
      });
    }, 2400);
    return () => clearInterval(id);
  }, []);

  const st = (id: string): Status => status[id] ?? "ok";
  const hot = useMemo(() => new Set(hover ? EDGES.filter(([a, b]) => a === hover || b === hover).map(([a, b]) => `${a}-${b}`) : []), [hover]);

  return (
    <Panel className="overflow-hidden">
      <div className="flex items-center justify-between border-b border-subtle bg-elevated px-4 py-2.5 text-xs">
        <span className="font-semibold text-ink">Agent Topology · Live Pipeline Simulation</span>
        <span className="inline-flex items-center gap-1.5 text-status-success"><i className="ping-dot" /> streaming</span>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-12">
        <aside className="lg:col-span-3 space-y-4 border-b border-subtle p-4 lg:border-b-0 lg:border-r">
          <div>
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted">Discovered agents</p>
            <ul className="space-y-1.5 text-xs">
              {NODES.map((n) => (
                <li key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)}
                  className="flex items-center justify-between rounded px-1.5 py-1 transition-colors hover:bg-elevated">
                  <span className="inline-flex items-center gap-2 text-ink">
                    <i className={`inline-block h-2 w-2 rounded-full ${st(n.id) !== "ok" ? "blink" : ""}`} style={{ background: st(n.id) === "ok" ? "#059669" : COLOR[st(n.id)] }} />
                    {n.label}
                  </span>
                  <span className="font-numeric text-[10px]" style={{ color: st(n.id) === "ok" ? "#059669" : COLOR[st(n.id)] }}>{LABEL[st(n.id)]}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="space-y-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-muted">Data flow</p>
            <LiveBar label="Messages / turn" value={flow.msg} />
            <LiveBar label="Evidence throughput" value={flow.thr} />
            <LiveBar label="Latency budget" value={flow.lat} tone="#0F172A" />
          </div>
        </aside>

        <div className="relative lg:col-span-9">
          <svg viewBox="0 0 740 320" className="h-full w-full min-h-[280px]" role="img" aria-label="Animated agent topology">
            <defs>
              <pattern id="topo-grid" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#CBD5E1" /></pattern>
              <radialGradient id="topo-fade"><stop offset="55%" stopColor="#fff" stopOpacity="0" /><stop offset="100%" stopColor="#fff" stopOpacity="1" /></radialGradient>
            </defs>
            <rect width="740" height="320" fill="url(#topo-grid)" opacity="0.7" />
            <rect width="740" height="320" fill="url(#topo-fade)" />

            {EDGES.map(([a, b], i) => {
              const A = node(a), B = node(b), key = `${a}-${b}`, on = hot.has(key);
              const bad = st(a) !== "ok" || st(b) !== "ok";
              const col = bad ? "#D97706" : "#2563EB";
              return (
                <g key={key}>
                  <path id={`e-${key}`} d={`M${A.x} ${A.y} L${B.x} ${B.y}`} stroke={col} strokeOpacity={on ? 0.9 : 0.3} strokeWidth={on ? 2.4 : 1.4} className="topo-flow" fill="none" />
                  {[0, 1].map((k) => (
                    <circle key={k} r={on ? 4 : 3} fill={col} className="topo-glow">
                      <animateMotion dur={`${2.2 + (i % 4) * 0.5}s`} begin={`${k * 1.1 + i * 0.2}s`} repeatCount="indefinite">
                        <mpath href={`#e-${key}`} />
                      </animateMotion>
                    </circle>
                  ))}
                </g>
              );
            })}

            {NODES.map((n) => {
              const s = st(n.id), c = COLOR[s];
              return (
                <g key={n.id} className="topo-node" onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)}>
                  <circle cx={n.x} cy={n.y} r={n.r} fill="none" stroke={c} strokeWidth="1.5" className="topo-ring" />
                  <circle cx={n.x} cy={n.y} r={n.r} fill="#fff" stroke={c} strokeWidth={n.id === "supervisor" ? 3 : 2} />
                  <circle cx={n.x} cy={n.y} r={n.r * 0.42} fill={c} opacity="0.9">
                    <animate attributeName="r" values={`${n.r * 0.36};${n.r * 0.5};${n.r * 0.36}`} dur="2.4s" repeatCount="indefinite" />
                  </circle>
                  {s !== "ok" && <text x={n.x} y={n.y - n.r - 6} textAnchor="middle" fontSize="13" fill={c} className="blink">{s === "crit" ? "✕" : "⚠"}</text>}
                  <text x={n.x} y={n.y + n.r + 15} textAnchor="middle" fontSize="11" fontWeight="600" fill="#0F172A">{n.label}</text>
                </g>
              );
            })}
          </svg>
          <ul className="pointer-events-none absolute bottom-2 left-3 space-y-0.5 font-numeric text-[10px] text-muted">
            {log.map((l, i) => <li key={l + i} style={{ opacity: 1 - i * 0.22 }}>› {l}</li>)}
          </ul>
        </div>
      </div>
      <p className="border-t border-subtle px-4 py-2 text-[11px] text-muted">
        Illustrative simulation of the LangGraph pipeline — status events are randomised for demonstration, not live telemetry. Real traces live in the Observatory.
      </p>
    </Panel>
  );
}

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
