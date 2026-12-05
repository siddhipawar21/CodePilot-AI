"use client";

import React, { useEffect, useState, useMemo, useCallback } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  MarkerType,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Layers,
  FileCode,
  RefreshCw,
  ExternalLink,
  Search,
  AlertTriangle,
  Database,
  Globe,
  GitBranch,
  MessageSquareCode,
  Send,
  ArrowRight,
  Network,
  ShieldAlert,
} from "lucide-react";
import { api } from "@/lib/api";

interface ArchitectureViewProps {
  repositoryId: number;
  repositoryName: string;
  onInspectFile: (filePath: string, startLine?: number, endLine?: number) => void;
}

const ROLE_ACCENT_MAP: Record<string, string> = {
  frontend: "#55D9C5",
  api: "#C7F36B",
  service: "#849B83",
  intelligence: "#55D9C5",
  model: "#C7F36B",
  config: "#E8A85B",
  test: "#849B83",
  docs: "#A5ADA2",
  module: "#849B83",
};

const SUGGESTED_ARCH_QUESTIONS = [
  "Explain the architecture of this project.",
  "Where is the main application entry point?",
  "How does authentication or security approval work?",
  "Which module handles database operations?",
  "Explain the frontend-backend communication flow.",
];

export default function ArchitectureView({
  repositoryId,
  repositoryName,
  onInspectFile,
}: ArchitectureViewProps) {
  const [graphData, setGraphData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [subView, setSubView] = useState<
    "modules" | "calls" | "classes" | "apis" | "febe" | "database" | "risks" | "ask"
  >("modules");
  const [edgeFilter, setEdgeFilter] = useState<"all" | "verified" | "inferred">("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<any>(null);

  // Architecture Q&A state
  const [archQuestion, setArchQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [archAnswer, setArchAnswer] = useState<any>(null);

  const loadGraph = useCallback(async () => {
    if (!repositoryId) return;
    setLoading(true);
    setError("");
    try {
      const data = await api.getArchitecture(repositoryId);
      setGraphData(data);
      if (data.nodes && data.nodes.length > 0) {
        setSelectedNodeId(data.nodes[0].id);
        setSelectedNode(data.nodes[0].data);
      } else {
        setSelectedNodeId(null);
        setSelectedNode(null);
      }
    } catch (err: any) {
      setError(err.message || "Failed loading architecture graph.");
    } finally {
      setLoading(false);
    }
  }, [repositoryId]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  const handleAskArchitecture = async (qOverride?: string) => {
    const q = (qOverride ?? archQuestion).trim();
    if (!q || !repositoryId) return;
    setArchQuestion(q);
    setAsking(true);
    try {
      const res = await api.askArchitectureQuestion(repositoryId, q);
      setArchAnswer(res);
    } catch (err: any) {
      setArchAnswer({ answer: `Error: ${err.message}`, citations: [] });
    } finally {
      setAsking(false);
    }
  };

  // Compute highlighted neighbor IDs when a node is selected
  const connectedNodeIds = useMemo(() => {
    const set = new Set<string>();
    if (!selectedNodeId || !graphData?.edges) return set;
    set.add(selectedNodeId);
    for (const e of graphData.edges) {
      if (e.source === selectedNodeId) set.add(e.target);
      if (e.target === selectedNodeId) set.add(e.source);
    }
    return set;
  }, [selectedNodeId, graphData]);

  const styledNodes: Node[] = useMemo(() => {
    if (!graphData?.nodes) return [];
    const q = searchQuery.trim().toLowerCase();
    return graphData.nodes.map((n: any) => {
      const roleColor = ROLE_ACCENT_MAP[n.data?.module_role] || "#C7F36B";
      const isSelected = selectedNodeId === n.id;
      const isNeighbor = connectedNodeIds.has(n.id);
      const matchesSearch =
        !q ||
        (n.data?.file_path || "").toLowerCase().includes(q) ||
        (n.data?.module_role || "").toLowerCase().includes(q) ||
        (n.data?.classes || []).some((c: string) => c.toLowerCase().includes(q)) ||
        (n.data?.functions || []).some((f: string) => f.toLowerCase().includes(q));

      const dimmed = (q && !matchesSearch) || (selectedNodeId && !isNeighbor && !q);

      return {
        ...n,
        data: {
          ...n.data,
          color: roleColor,
          label: (
            <div className="text-left">
              <div className="flex items-center justify-between gap-2">
                <span
                  className="rounded-[3px] px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase"
                  style={{ backgroundColor: `${roleColor}22`, color: roleColor }}
                >
                  {n.data.module_role}
                </span>
                <span className="font-mono text-[9px] text-[#A5ADA2]">
                  in:{n.data.fan_in ?? 0} out:{n.data.fan_out ?? 0}
                </span>
              </div>
              <div className="mt-1 truncate font-mono text-xs font-semibold text-[#F4F4EC]">
                {n.data.label}
              </div>
              <div className="mt-0.5 font-mono text-[10px] text-[#849B83]">
                {n.data.symbol_count} symbols · {n.data.line_count} lines
              </div>
            </div>
          ),
        },
        style: {
          background: "#191F1B",
          color: "#F4F4EC",
          border: isSelected
            ? "1.75px solid #C7F36B"
            : matchesSearch && q
            ? "1.75px solid #55D9C5"
            : `1px solid ${roleColor}55`,
          borderLeft: `3px solid ${roleColor}`,
          borderRadius: "5px",
          padding: "9px 11px",
          width: 230,
          opacity: dimmed ? 0.3 : 1,
          boxShadow: isSelected
            ? "0 0 0 3px rgba(199, 243, 107, 0.14)"
            : "0 2px 8px rgba(0,0,0,0.35)",
          cursor: "pointer",
        },
      };
    });
  }, [graphData, selectedNodeId, connectedNodeIds, searchQuery]);

  const styledEdges: Edge[] = useMemo(() => {
    if (!graphData?.edges) return [];
    return graphData.edges
      .filter((e: any) => {
        if (edgeFilter === "verified") return e.data?.verified === true;
        if (edgeFilter === "inferred") return e.data?.verified === false;
        return true;
      })
      .map((e: any) => {
        const isVerified = e.data?.verified === true;
        const isHighlighted =
          selectedNodeId && (e.source === selectedNodeId || e.target === selectedNodeId);
        return {
          ...e,
          animated: !isVerified || Boolean(isHighlighted),
          style: {
            stroke: isHighlighted ? "#55D9C5" : isVerified ? "#C7F36B" : "#E8A85B",
            strokeWidth: isHighlighted ? 2.4 : isVerified ? 1.5 : 1.3,
            strokeDasharray: isVerified ? undefined : "5 4",
            opacity: selectedNodeId && !isHighlighted ? 0.18 : 0.92,
          },
          labelStyle: {
            fill: isHighlighted ? "#55D9C5" : isVerified ? "#C7F36B" : "#E8A85B",
            fontSize: 9.5,
            fontFamily: "JetBrains Mono, monospace",
            fontWeight: 600,
          },
          labelBgStyle: { fill: "#101411", fillOpacity: 0.92 },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: isHighlighted ? "#55D9C5" : isVerified ? "#C7F36B" : "#E8A85B",
          },
        };
      });
  }, [graphData, edgeFilter, selectedNodeId]);

  const stats = graphData?.stats || {};

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-[#111827] p-5">
        <div>
          <div className="flex items-center gap-2">
            <Layers className="h-5 w-5 text-[#6366F1]" />
            <h2 className="text-lg font-bold text-white">Architecture Intelligence Explorer</h2>
            <span className="rounded-full bg-[#6366F1]/15 px-2.5 py-0.5 font-mono text-xs text-[#6366F1]">
              {repositoryName}
            </span>
          </div>
          <p className="mt-1 text-xs text-[#94A3B8]">
            Verified AST module imports, function calls, class inheritance, API maps, frontend↔backend links, DB schemas, and circular dependency detection.
          </p>
        </div>

        <button
          onClick={loadGraph}
          disabled={loading}
          className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800/80 px-3.5 py-2 text-xs font-medium text-white hover:border-[#06B6D4]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Analysis
        </button>
      </div>

      {/* KPI Summary Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {[
          { label: "Verified Edges", value: stats.verified_edges ?? 0, color: "text-[#22C55E]" },
          { label: "Inferred Flows", value: stats.inferred_edges ?? 0, color: "text-[#F59E0B]" },
          { label: "API Endpoints", value: stats.api_endpoint_count ?? 0, color: "text-[#06B6D4]" },
          { label: "DB Models", value: stats.db_table_count ?? 0, color: "text-[#6366F1]" },
          { label: "Circular Deps", value: stats.circular_dependency_count ?? 0, color: (stats.circular_dependency_count ?? 0) > 0 ? "text-[#EF4444]" : "text-[#22C55E]" },
          { label: "Arch Risks", value: stats.risk_count ?? 0, color: (stats.risk_count ?? 0) > 0 ? "text-[#F59E0B]" : "text-[#22C55E]" },
        ].map((kpi) => (
          <div key={kpi.label} className="rounded-xl border border-slate-800 bg-[#111827] p-3.5">
            <div className="text-[11px] text-[#94A3B8]">{kpi.label}</div>
            <div className={`mt-1 font-mono text-xl font-bold ${kpi.color}`}>{kpi.value}</div>
          </div>
        ))}
      </div>

      {/* Sub-view Switcher */}
      <div className="flex flex-wrap gap-1.5 rounded-2xl border border-slate-800 bg-[#111827] p-2 text-xs">
        {[
          { id: "modules", label: "Module Dependency Graph", icon: Network },
          { id: "calls", label: `Call Graph (${graphData?.call_graph?.edges?.length || 0})`, icon: GitBranch },
          { id: "classes", label: `Classes (${graphData?.class_inheritance?.classes?.length || 0})`, icon: Layers },
          { id: "apis", label: `API Map (${graphData?.api_endpoints?.length || 0})`, icon: Globe },
          { id: "febe", label: `Frontend↔Backend (${graphData?.frontend_backend_map?.confirmed_count || 0})`, icon: ArrowRight },
          { id: "database", label: `DB Schema (${graphData?.database_map?.tables?.length || 0})`, icon: Database },
          { id: "risks", label: `Cycles & Risks (${graphData?.architecture_risks?.length || 0})`, icon: ShieldAlert },
          { id: "ask", label: "Ask Architecture AI", icon: MessageSquareCode },
        ].map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              onClick={() => setSubView(tab.id as any)}
              className={`flex items-center gap-1.5 rounded-xl px-3 py-2 font-semibold transition ${
                subView === tab.id
                  ? "bg-[#6366F1] text-white shadow"
                  : "text-slate-400 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 p-3 text-xs text-[#EF4444]">
          {error}
        </div>
      )}

      {/* VIEW 1: INTERACTIVE REACT FLOW MODULE GRAPH */}
      {subView === "modules" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="relative w-full max-w-sm">
              <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search module, symbol, or layer..."
                className="w-full rounded-xl border border-slate-800 bg-[#111827] py-2 pl-9 pr-3 text-xs text-white focus:border-[#6366F1] focus:outline-none"
              />
            </div>

            <div className="flex rounded-xl border border-slate-800 bg-[#0B1020] p-1 text-xs">
              {[
                { id: "all", label: `All (${stats.total_edges || 0})` },
                { id: "verified", label: `Confirmed (${stats.verified_edges || 0})` },
                { id: "inferred", label: `Inferred (${stats.inferred_edges || 0})` },
              ].map((t) => (
                <button
                  key={t.id}
                  onClick={() => setEdgeFilter(t.id as any)}
                  className={`rounded-lg px-3 py-1 font-medium ${
                    edgeFilter === t.id ? "bg-[#6366F1] text-white" : "text-slate-400 hover:text-white"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-4">
            <div className="h-[560px] overflow-hidden rounded-2xl border border-slate-800 bg-[#0B1020] lg:col-span-3">
              {loading ? (
                <div className="flex h-full items-center justify-center text-sm text-slate-400">
                  Extracting verified AST dependencies and architecture maps...
                </div>
              ) : styledNodes.length === 0 ? (
                <div className="flex h-full items-center justify-center text-sm text-slate-400">
                  No indexed files available for architecture visualization.
                </div>
              ) : (
                <ReactFlow
                  nodes={styledNodes}
                  edges={styledEdges}
                  onNodeClick={(_, node) => {
                    setSelectedNodeId(node.id);
                    const rawNode = graphData?.nodes?.find((n: any) => n.id === node.id);
                    if (rawNode) setSelectedNode(rawNode.data);
                  }}
                  onPaneClick={() => setSelectedNodeId(null)}
                  fitView
                  attributionPosition="bottom-left"
                >
                  <Background color="#263128" gap={22} />
                  <Controls />
                  <MiniMap
                    nodeColor={(n: any) => n.data?.color || "#C7F36B"}
                    maskColor="rgba(16, 20, 17, 0.78)"
                    style={{ backgroundColor: "#191F1B", border: "1px solid rgba(132,155,131,0.22)" }}
                  />
                </ReactFlow>
              )}
            </div>

            {/* Selected Node Details */}
            <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-[#111827] p-5">
              {selectedNode ? (
                <div className="space-y-4">
                  <div>
                    <span className="rounded-full bg-[#06B6D4]/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase text-[#06B6D4]">
                      {selectedNode.module_role} Layer
                    </span>
                    <h3 className="mt-2 break-all font-mono text-xs font-bold text-white">
                      {selectedNode.file_path}
                    </h3>
                    <p className="mt-1 text-[11px] text-slate-400">
                      {selectedNode.language} • {selectedNode.line_count} lines • Fan-in: {selectedNode.fan_in ?? 0} • Fan-out: {selectedNode.fan_out ?? 0}
                    </p>
                  </div>

                  <button
                    onClick={() => onInspectFile(selectedNode.file_path, 1, selectedNode.line_count)}
                    className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#6366F1] px-4 py-2 text-xs font-semibold text-white hover:bg-[#5558E6]"
                  >
                    <FileCode className="h-4 w-4" />
                    Inspect Source File
                    <ExternalLink className="h-3.5 w-3.5" />
                  </button>

                  {selectedNode.classes?.length > 0 && (
                    <div>
                      <h4 className="text-[11px] font-semibold uppercase text-slate-400">Classes</h4>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {selectedNode.classes.map((cls: string) => (
                          <span key={cls} className="rounded border border-slate-700 bg-[#0B1020] px-2 py-0.5 font-mono text-[11px] text-[#22C55E]">
                            {cls}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {selectedNode.functions?.length > 0 && (
                    <div>
                      <h4 className="text-[11px] font-semibold uppercase text-slate-400">Functions</h4>
                      <div className="mt-1.5 max-h-36 space-y-1 overflow-y-auto">
                        {selectedNode.functions.map((fn: string) => (
                          <div key={fn} className="rounded border border-slate-800 bg-[#0B1020] px-2 py-1 font-mono text-[11px] text-slate-200">
                            {fn}()
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-center text-xs text-slate-400">
                  Click any node to highlight its direct dependencies and inspect symbols.
                </div>
              )}

              <div className="mt-5 border-t border-[var(--cp-border)] pt-3 text-[11px] text-[var(--cp-text-secondary)]">
                <div className="cp-kicker mb-2">EDGE EVIDENCE LEGEND</div>
                <div className="mt-1.5 flex items-center gap-2">
                  <span className="h-0.5 w-5 bg-[#C7F36B]" />
                  <span>Confirmed AST Import / HTTP Match</span>
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <span className="h-0.5 w-5 border-b border-dashed border-[#E8A85B]" />
                  <span>Inferred Cross-Layer Flow</span>
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <span className="h-0.5 w-5 bg-[#55D9C5]" />
                  <span>Selected Node Dependencies</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* VIEW 2: FUNCTION CALL GRAPH */}
      {subView === "calls" && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white">Cross-File Function Call Graph</h3>
            <span className="text-xs text-slate-400">
              Verified Direct: {graphData?.call_graph?.stats?.verified_direct_calls ?? 0} • Inferred: {graphData?.call_graph?.stats?.inferred_calls ?? 0}
            </span>
          </div>
          <div className="mt-4 max-h-[500px] space-y-2 overflow-y-auto">
            {(graphData?.call_graph?.edges || []).length === 0 ? (
              <p className="text-xs text-slate-400">No cross-file function call edges resolved in indexed files.</p>
            ) : (
              graphData.call_graph.edges.map((e: any) => (
                <div key={e.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs">
                  <div className="flex flex-wrap items-center gap-2 font-mono">
                    <button
                      onClick={() => onInspectFile(e.caller_file, e.call_line, e.call_line + 10)}
                      className="text-[#06B6D4] hover:underline"
                    >
                      {e.source}
                    </button>
                    <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
                    <button
                      onClick={() => onInspectFile(e.target_file, 1, 40)}
                      className="text-[#22C55E] hover:underline"
                    >
                      {e.target}
                    </button>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                      e.verified ? "bg-[#22C55E]/15 text-[#22C55E]" : "bg-[#F59E0B]/15 text-[#F59E0B]"
                    }`}
                  >
                    {e.verified ? "Confirmed Direct" : "Inferred"} (L{e.call_line})
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* VIEW 3: CLASS INHERITANCE */}
      {subView === "classes" && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
          <h3 className="text-sm font-bold text-white">Class Inheritance Hierarchy</h3>
          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
            {(graphData?.class_inheritance?.edges || []).length === 0 ? (
              <p className="text-xs text-slate-400">No explicit class inheritance hierarchies detected.</p>
            ) : (
              graphData.class_inheritance.edges.map((e: any, idx: number) => (
                <div key={idx} className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs">
                  <div className="font-mono">
                    <span className="font-bold text-white">{e.source}</span>{" "}
                    <span className="text-slate-400">{e.relationship}</span>{" "}
                    <span className="font-semibold text-[#6366F1]">{e.target}</span>
                  </div>
                  <button
                    onClick={() => onInspectFile(e.file_path, e.line_number, e.line_number + 20)}
                    className="font-mono text-[11px] text-[#06B6D4] hover:underline"
                  >
                    {e.file_path}:{e.line_number}
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* VIEW 4: API ENDPOINT MAP */}
      {subView === "apis" && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
          <h3 className="text-sm font-bold text-white">Discovered API Endpoint Map</h3>
          <div className="mt-4 max-h-[500px] space-y-2 overflow-y-auto">
            {(graphData?.api_endpoints || []).length === 0 ? (
              <p className="text-xs text-slate-400">No REST API route decorators detected in indexed files.</p>
            ) : (
              graphData.api_endpoints.map((ep: any, idx: number) => (
                <div key={idx} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs">
                  <div className="flex items-center gap-2.5 font-mono">
                    <span className="rounded bg-[#6366F1]/20 px-2 py-0.5 text-[10px] font-bold text-[#6366F1]">
                      {ep.method}
                    </span>
                    <span className="font-semibold text-white">{ep.path}</span>
                    <span className="text-slate-400">→ {ep.handler}()</span>
                  </div>
                  <button
                    onClick={() => onInspectFile(ep.file_path, ep.line_number, ep.line_number + 25)}
                    className="font-mono text-[11px] text-[#06B6D4] hover:underline"
                  >
                    {ep.file_path}:{ep.line_number}
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* VIEW 5: FRONTEND TO BACKEND MAP */}
      {subView === "febe" && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
          <h3 className="text-sm font-bold text-white">Frontend ↔ Backend Communication Map</h3>
          <p className="mt-1 text-xs text-slate-400">
            Confirmed URL matches link frontend HTTP calls directly to backend route handlers.
          </p>
          <div className="mt-4 max-h-[500px] space-y-2 overflow-y-auto">
            {(graphData?.frontend_backend_map?.connections || []).length === 0 ? (
              <p className="text-xs text-slate-400">No static frontend HTTP client calls detected.</p>
            ) : (
              graphData.frontend_backend_map.connections.map((c: any, idx: number) => (
                <div key={idx} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs">
                  <div className="space-y-0.5 font-mono">
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => onInspectFile(c.frontend_file, c.frontend_line, c.frontend_line + 10)}
                        className="text-[#06B6D4] hover:underline"
                      >
                        {c.frontend_file}:{c.frontend_line}
                      </button>
                      <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
                      <span className="font-bold text-white">
                        {c.method} {c.endpoint}
                      </span>
                    </div>
                    {c.backend_file && (
                      <div className="text-[11px] text-slate-400">
                        Handled by{" "}
                        <button
                          onClick={() => onInspectFile(c.backend_file, c.backend_line, c.backend_line + 20)}
                          className="text-[#22C55E] hover:underline"
                        >
                          {c.backend_file}:{c.backend_line} ({c.backend_handler})
                        </button>
                      </div>
                    )}
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                      c.verified ? "bg-[#22C55E]/15 text-[#22C55E]" : "bg-[#F59E0B]/15 text-[#F59E0B]"
                    }`}
                  >
                    {c.verified ? "Confirmed Match" : "Unresolved / Dynamic"}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* VIEW 6: DATABASE RELATIONSHIP MAP */}
      {subView === "database" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
            <h3 className="text-sm font-bold text-white">ORM Models & Tables</h3>
            <div className="mt-3 max-h-[480px] space-y-2.5 overflow-y-auto">
              {(graphData?.database_map?.tables || []).length === 0 ? (
                <p className="text-xs text-slate-400">No SQLAlchemy / ORM models detected.</p>
              ) : (
                graphData.database_map.tables.map((t: any, idx: number) => (
                  <div key={idx} className="rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold text-[#22C55E]">
                        {t.model_name} <span className="text-slate-400">({t.table_name})</span>
                      </span>
                      <button
                        onClick={() => onInspectFile(t.file_path, t.line_number, t.line_number + 25)}
                        className="font-mono text-[11px] text-[#06B6D4] hover:underline"
                      >
                        {t.file_path}:{t.line_number}
                      </button>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1">
                      {(t.columns || []).map((col: string) => (
                        <span key={col} className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                          {col}
                        </span>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
            <h3 className="text-sm font-bold text-white">Confirmed Foreign Key Relationships</h3>
            <div className="mt-3 max-h-[480px] space-y-2 overflow-y-auto">
              {(graphData?.database_map?.relationships || []).length === 0 ? (
                <p className="text-xs text-slate-400">No ForeignKey links detected.</p>
              ) : (
                graphData.database_map.relationships.map((r: any, idx: number) => (
                  <div key={idx} className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#0B1020] p-3 font-mono text-xs">
                    <div>
                      <span className="text-white">{r.source_table}</span>{" "}
                      <span className="text-[#06B6D4]">→ FK →</span>{" "}
                      <span className="text-[#22C55E]">
                        {r.target_table}.{r.target_column}
                      </span>
                    </div>
                    <span className="rounded bg-[#22C55E]/15 px-2 py-0.5 text-[10px] text-[#22C55E]">
                      Verified
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {/* VIEW 7: CIRCULAR DEPENDENCIES & ARCHITECTURE RISKS */}
      {subView === "risks" && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
            <h3 className="text-sm font-bold text-white">
              Detected Architecture Risks & Circular Dependencies
            </h3>
            <div className="mt-4 space-y-3">
              {(graphData?.architecture_risks || []).length === 0 ? (
                <div className="rounded-xl border border-[#22C55E]/30 bg-[#22C55E]/10 p-4 text-xs text-[#22C55E]">
                  No circular dependencies, layer violations, or critical architectural risks detected.
                </div>
              ) : (
                graphData.architecture_risks.map((r: any) => (
                  <div key={r.id} className="rounded-xl border border-slate-800 bg-[#0B1020] p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <AlertTriangle
                          className={`h-4 w-4 ${
                            r.severity === "high" ? "text-[#EF4444]" : "text-[#F59E0B]"
                          }`}
                        />
                        <span className="font-bold text-white">{r.title}</span>
                      </div>
                      <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-[10px] font-bold uppercase text-slate-300">
                        {r.category} • {r.severity}
                      </span>
                    </div>
                    <p className="mt-2 font-mono text-[11px] text-slate-300">{r.description}</p>
                    <p className="mt-2 text-[11px] text-[#06B6D4]">Recommendation: {r.recommendation}</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {(r.affected_files || []).map((fp: string) => (
                        <button
                          key={fp}
                          onClick={() => onInspectFile(fp, 1, 50)}
                          className="rounded border border-slate-700 px-2 py-0.5 font-mono text-[10px] text-slate-300 hover:border-[#06B6D4] hover:text-white"
                        >
                          {fp}
                        </button>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {/* VIEW 8: ASK ARCHITECTURE AI */}
      {subView === "ask" && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
          <div>
            <h3 className="text-sm font-bold text-white">Natural-Language Architecture Assistant</h3>
            <p className="mt-1 text-xs text-slate-400">
              Ask questions about system design, request flows, entry points, authentication, or database layers — backed by exact source citations.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {SUGGESTED_ARCH_QUESTIONS.map((q) => (
              <button
                key={q}
                onClick={() => handleAskArchitecture(q)}
                className="rounded-xl border border-slate-700 bg-[#0B1020] px-3 py-1.5 text-xs text-slate-300 hover:border-[#6366F1] hover:text-white"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={archQuestion}
              onChange={(e) => setArchQuestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAskArchitecture()}
              placeholder="Ask anything about the repository architecture..."
              className="flex-1 rounded-xl border border-slate-800 bg-[#0B1020] px-4 py-2.5 text-xs text-white focus:border-[#6366F1] focus:outline-none"
            />
            <button
              onClick={() => handleAskArchitecture()}
              disabled={asking || !archQuestion.trim()}
              className="flex items-center gap-2 rounded-xl bg-[#6366F1] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[#5558E6] disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              {asking ? "Analyzing..." : "Ask"}
            </button>
          </div>

          {archAnswer && (
            <div className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1020] p-4">
              <div className="whitespace-pre-wrap text-xs leading-relaxed text-slate-200">
                {archAnswer.answer}
              </div>
              {archAnswer.citations?.length > 0 && (
                <div className="border-t border-slate-800 pt-3">
                  <div className="text-[11px] font-semibold uppercase text-slate-400">
                    Verified Source Citations
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {archAnswer.citations.map((c: any, idx: number) => (
                      <button
                        key={idx}
                        onClick={() => onInspectFile(c.file_path, c.start_line, c.end_line)}
                        className="rounded-lg border border-slate-700 bg-[#111827] px-2.5 py-1 font-mono text-[11px] text-[#06B6D4] hover:border-[#06B6D4]"
                      >
                        {c.file_path}:{c.start_line}–{c.end_line}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
