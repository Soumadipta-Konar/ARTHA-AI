import { useEffect, useMemo, useRef, useState } from "react";
import cytoscape, { type Core } from "cytoscape";
import { GitBranch, Maximize2, RefreshCw } from "lucide-react";
import { fetchGraphHealth, fetchGraphSubgraph } from "../api/client";
import { Panel, StatusBadge } from "../components/ui";
import type { GraphEdgeData, GraphHealthResponse, GraphNodeData } from "../types/api";

export function GraphExplorerPage() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<Core | null>(null);

  const [graphHealth, setGraphHealth] = useState<GraphHealthResponse | null>(null);
  const [nodes, setNodes] = useState<GraphNodeData[]>([]);
  const [edges, setEdges] = useState<GraphEdgeData[]>([]);
  const [labelFilter, setLabelFilter] = useState<string>("ALL");
  const [selectedNode, setSelectedNode] = useState<GraphNodeData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadGraph() {
    setLoading(true);
    try {
      const [h, sub] = await Promise.all([fetchGraphHealth(), fetchGraphSubgraph(90)]);
      setGraphHealth(h);
      setNodes(sub.nodes || []);
      setEdges(sub.edges || []);
      if (sub.nodes?.length) {
        setSelectedNode(sub.nodes[0]);
      }
      setError(null);
    } catch {
      setError("Unable to load Knowledge Graph subgraph.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadGraph();
  }, []);

  const nodeLabels = useMemo(() => {
    const unique = Array.from(new Set(nodes.map((n) => n.label).filter(Boolean)));
    return ["ALL", ...unique];
  }, [nodes]);

  const filteredNodes = useMemo(() => {
    if (labelFilter === "ALL") return nodes;
    return nodes.filter((n) => n.label === labelFilter);
  }, [nodes, labelFilter]);

  const filteredNodeIds = useMemo(
    () => new Set(filteredNodes.map((n) => n.id)),
    [filteredNodes]
  );

  const filteredEdges = useMemo(
    () => edges.filter((e) => filteredNodeIds.has(e.source) && filteredNodeIds.has(e.target)),
    [edges, filteredNodeIds]
  );

  const connectedEdges = useMemo(() => {
    if (!selectedNode) return [];
    return edges.filter((e) => e.source === selectedNode.id || e.target === selectedNode.id);
  }, [edges, selectedNode]);

  useEffect(() => {
    if (!containerRef.current || loading || filteredNodes.length === 0) return;

    const cy = cytoscape({
      container: containerRef.current,
      elements: [
        ...filteredNodes.map((n) => ({
          data: {
            id: n.id,
            label: `${n.name || n.id}`,
            nodeType: n.label,
          },
        })),
        ...filteredEdges.map((e, idx) => ({
          data: {
            id: e.id || `edge-${idx}`,
            source: e.source,
            target: e.target,
            label: e.rel_type,
          },
        })),
      ],
      style: [
        {
          selector: "node",
          style: {
            "background-color": "#0F172A",
            label: "data(label)",
            color: "#0F172A",
            "font-size": "10px",
            "text-valign": "bottom",
            "text-margin-y": 5,
            "text-max-width": "110px",
            "text-wrap": "ellipsis",
            width: 24,
            height: 24,
            "border-width": 2,
            "border-color": "#E2E8F0",
          },
        },
        {
          selector: 'node[nodeType = "Product"]',
          style: {
            "background-color": "#2563EB",
            width: 32,
            height: 32,
          },
        },
        {
          selector: 'node[nodeType = "WarrantyPolicy"], node[nodeType = "Warranty"]',
          style: {
            "background-color": "#059669",
          },
        },
        {
          selector: "node:selected",
          style: {
            "border-color": "#2563EB",
            "border-width": 3,
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.5,
            "line-color": "#CBD5E1",
            "target-arrow-color": "#94A3B8",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            label: "data(label)",
            "font-size": "8px",
            color: "#64748B",
            "text-rotation": "autorotate",
          },
        },
      ],
      layout: {
        name: "cose",
        animate: false,
        nodeRepulsion: () => 5500,
        idealEdgeLength: () => 95,
        padding: 24,
      },
    });

    cy.on("tap", "node", (evt) => {
      const id = evt.target.id();
      const found = nodes.find((n) => n.id === id);
      if (found) setSelectedNode(found);
    });

    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [filteredNodes, filteredEdges, loading, nodes]);

  function handleFit() {
    cyRef.current?.fit(undefined, 28);
  }

  return (
    <div className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Knowledge Graph Explorer
          </h1>
          <p className="text-sm text-muted">
            Interactive public product, specification, warranty, and alternative relationship graph.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={graphHealth?.neo4j_connected ? "success" : "blue"}>
            <GitBranch className="h-3 w-3" />
            {graphHealth?.neo4j_connected
              ? "Neo4j AuraDB Live"
              : `Backend: ${graphHealth?.graph_backend || "Local Snapshot"}`}
          </StatusBadge>
          <span className="font-numeric text-xs text-muted">
            {filteredNodes.length} nodes · {filteredEdges.length} edges
          </span>
        </div>
      </div>

      <Panel className="p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {nodeLabels.map((lbl) => (
            <button
              key={lbl}
              type="button"
              onClick={() => setLabelFilter(lbl)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                labelFilter === lbl
                  ? "border-navy bg-navy text-white"
                  : "border-subtle bg-surface text-muted hover:bg-elevated hover:text-ink"
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleFit}
            className="inline-flex items-center gap-1 rounded-md border border-subtle bg-surface px-2.5 py-1 text-xs font-medium text-ink hover:bg-elevated"
          >
            <Maximize2 className="h-3.5 w-3.5" /> Fit View
          </button>
          <button
            type="button"
            onClick={loadGraph}
            className="inline-flex items-center gap-1 rounded-md border border-subtle bg-surface px-2.5 py-1 text-xs font-medium text-ink hover:bg-elevated"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
      </Panel>

      {error && (
        <div className="rounded-md border border-status-danger/30 bg-red-50 px-4 py-3 text-sm text-status-danger">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Panel className="lg:col-span-8 overflow-hidden">
          {loading ? (
            <div className="h-[540px] animate-pulse bg-elevated" />
          ) : filteredNodes.length === 0 ? (
            <div className="h-[540px] flex items-center justify-center text-sm text-muted">
              No graph nodes available. Run Knowledge Graph ingestion from Admin API to populate nodes.
            </div>
          ) : (
            <div
              ref={containerRef}
              className="h-[540px] w-full bg-surface"
              aria-label="Interactive Cytoscape Knowledge Graph"
            />
          )}
        </Panel>

        <Panel className="lg:col-span-4 p-4 space-y-4 h-[540px] overflow-y-auto">
          <div className="border-b border-subtle pb-2.5">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
              Node & Evidence Inspector
            </h2>
          </div>

          {selectedNode ? (
            <div className="space-y-4 text-xs">
              <div>
                <StatusBadge tone="blue">{selectedNode.label}</StatusBadge>
                <h3 className="mt-2 text-base font-semibold text-ink">{selectedNode.name}</h3>
                <p className="font-numeric text-[11px] text-muted">{selectedNode.id}</p>
              </div>

              {selectedNode.properties && Object.keys(selectedNode.properties).length > 0 && (
                <div className="space-y-1.5">
                  <p className="text-[11px] font-semibold uppercase text-muted">Properties</p>
                  <dl className="rounded-md border border-subtle bg-elevated p-3 space-y-1.5">
                    {Object.entries(selectedNode.properties).map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-2">
                        <dt className="text-muted capitalize">{k.replace(/_/g, " ")}</dt>
                        <dd className="font-numeric text-ink text-right break-all">
                          {String(v)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )}

              <div className="space-y-1.5">
                <p className="text-[11px] font-semibold uppercase text-muted">
                  Connected Relationships ({connectedEdges.length})
                </p>
                {connectedEdges.length === 0 ? (
                  <p className="text-muted">No connected edges in current subgraph.</p>
                ) : (
                  <div className="space-y-1.5">
                    {connectedEdges.map((e, i) => {
                      const otherId = e.source === selectedNode.id ? e.target : e.source;
                      const other = nodes.find((n) => n.id === otherId);
                      return (
                        <button
                          key={i}
                          type="button"
                          onClick={() => other && setSelectedNode(other)}
                          className="w-full text-left rounded border border-subtle bg-elevated px-2.5 py-2 hover:border-accent"
                        >
                          <span className="font-numeric text-[10px] text-accent block">
                            {e.source === selectedNode.id ? `OUT · ${e.rel_type}` : `IN · ${e.rel_type}`}
                          </span>
                          <span className="font-medium text-ink">
                            {other?.name || otherId}
                          </span>
                          {e.doc_key && (
                            <span className="block text-[10px] text-muted">Source: {e.doc_key}</span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <p className="text-xs text-muted">Click any node in the graph canvas to inspect its details.</p>
          )}
        </Panel>
      </div>
    </div>
  );
}
