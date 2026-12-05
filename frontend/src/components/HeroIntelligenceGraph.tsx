"use client";

import React, { useState } from "react";
import { ArrowUpRight } from "lucide-react";

interface GraphNodeMeta {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  tag: string;
  label: string;
  sub: string;
  kind: "repo" | "module" | "symbol" | "gate";
  detail: string;
  citation: string;
  targetTab: string;
}

const NODES: GraphNodeMeta[] = [
  {
    id: "repo",
    x: 215,
    y: 162,
    w: 170,
    h: 58,
    tag: "REPO // ROOT",
    label: "codebase.git",
    sub: "AST + Qdrant Index",
    kind: "repo",
    detail: "Tree-sitter multi-language parser extracts classes, functions, imports, and line boundaries.",
    citation: "10 languages · SHA-256 indexed",
    targetTab: "repositories",
  },
  {
    id: "rag",
    x: 24,
    y: 36,
    w: 162,
    h: 54,
    tag: "01 // RAG SIGNAL",
    label: "rag/retriever.py",
    sub: "Hybrid Vector + BM25",
    kind: "module",
    detail: "Fuses Qdrant semantic search with exact symbol lookup and multi-hop call expansion.",
    citation: "verify_chunks() · L14–L89",
    targetTab: "chat",
  },
  {
    id: "arch",
    x: 412,
    y: 36,
    w: 164,
    h: 54,
    tag: "02 // GRAPH",
    label: "architecture/analyzer.py",
    sub: "Imports · APIs · Cycles",
    kind: "module",
    detail: "Resolves confirmed AST imports, DB ForeignKeys, REST routes, and circular dependencies.",
    citation: "build_full_architecture() · L420",
    targetTab: "architecture",
  },
  {
    id: "sec",
    x: 24,
    y: 286,
    w: 162,
    h: 54,
    tag: "03 // AUDIT",
    label: "security_auditor/engine.py",
    sub: "12 Rules · Redacted",
    kind: "symbol",
    detail: "Deterministic SQLi, XSS, secret, auth, and CVE checks with zero credential exposure.",
    citation: "scan_repository() · CWE mapped",
    targetTab: "security",
  },
  {
    id: "test",
    x: 222,
    y: 294,
    w: 156,
    h: 54,
    tag: "04 // SANDBOX",
    label: "testing/executor.py",
    sub: "TestForge AI Runner",
    kind: "symbol",
    detail: "Generates unit & regression tests and runs approved suites inside isolated workspaces.",
    citation: "execute_approved_suite() · 403 gated",
    targetTab: "testforge",
  },
  {
    id: "mcp",
    x: 412,
    y: 286,
    w: 164,
    h: 54,
    tag: "05 // HUMAN GATE",
    label: "agent_mode + mcp",
    sub: "SHA-256 Patch & PR",
    kind: "gate",
    detail: "Binds every proposed patch and GitHub PR to cryptographic human approval before execution.",
    citation: "ApprovalManager · Zero auto-push",
    targetTab: "agent",
  },
];

const EDGES = [
  { from: "rag", to: "repo", label: "citations", color: "#55D9C5", dashed: true },
  { from: "repo", to: "arch", label: "AST imports", color: "#C7F36B", dashed: false },
  { from: "repo", to: "sec", label: "static scan", color: "#E8A85B", dashed: false },
  { from: "repo", to: "test", label: "regression", color: "#55D9C5", dashed: true },
  { from: "repo", to: "mcp", label: "diff + PR", color: "#C7F36B", dashed: false },
  { from: "test", to: "mcp", label: "verified", color: "#849B83", dashed: true },
];

function nodeCenter(n: GraphNodeMeta) {
  return { cx: n.x + n.w / 2, cy: n.y + n.h / 2 };
}

interface HeroIntelligenceGraphProps {
  backendHealthy: boolean;
  indexedCount: number;
  onJumpToTab: (tab: string) => void;
}

export default function HeroIntelligenceGraph({
  backendHealthy,
  indexedCount,
  onJumpToTab,
}: HeroIntelligenceGraphProps) {
  const [activeId, setActiveId] = useState<string>("repo");
  const activeNode = NODES.find((n) => n.id === activeId) || NODES[0];

  return (
    <div className="cp-panel overflow-hidden">
      {/* Top Technical Telemetry Header */}
      <div className="flex items-center justify-between border-b border-[var(--cp-border)] bg-[var(--cp-bg)] px-4 py-2.5">
        <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--cp-text-secondary)]">
          <span
            className={`h-2 w-2 rounded-full ${
              backendHealthy ? "bg-[#C7F36B] cp-pulse-soft" : "bg-[#E8A85B]"
            }`}
          />
          <span>LIVE INTELLIGENCE TOPOLOGY</span>
        </div>
        <div className="font-mono text-[10px] text-[var(--cp-text-muted)]">
          {backendHealthy ? `SYS:ONLINE · ${indexedCount} REPOS INDEXED` : "SYS:STANDBY"}
        </div>
      </div>

      {/* Interactive SVG Repository Topology */}
      <div className="cp-grid-fine relative bg-[#101411] px-3 py-3">
        <svg
          viewBox="0 0 600 375"
          className="h-auto w-full select-none"
          role="img"
          aria-label="Interactive CodePilot repository intelligence graph showing RAG retrieval, AST dependencies, security audit, TestForge sandbox, and MCP approval gate"
        >
          <defs>
            <marker
              id="cp-arrow-lime"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#C7F36B" />
            </marker>
            <marker
              id="cp-arrow-cyan"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#55D9C5" />
            </marker>
          </defs>

          {/* Subtle coordinate ticks */}
          <text x="12" y="18" fill="#637062" fontSize="8" fontFamily="monospace">
            GRAPH://AST-RAG-v2.6
          </text>
          <text x="488" y="18" fill="#637062" fontSize="8" fontFamily="monospace">
            VERIFIED:TRUE
          </text>

          {/* Edges */}
          {EDGES.map((edge, idx) => {
            const fromN = NODES.find((n) => n.id === edge.from)!;
            const toN = NODES.find((n) => n.id === edge.to)!;
            const p1 = nodeCenter(fromN);
            const p2 = nodeCenter(toN);
            const isActive = activeId === edge.from || activeId === edge.to;
            const midX = (p1.cx + p2.cx) / 2;
            const midY = (p1.cy + p2.cy) / 2;

            return (
              <g key={idx}>
                <line
                  x1={p1.cx}
                  y1={p1.cy}
                  x2={p2.cx}
                  y2={p2.cy}
                  stroke={edge.color}
                  strokeWidth={isActive ? 1.8 : 1.1}
                  strokeOpacity={isActive ? 0.95 : 0.35}
                  strokeDasharray={edge.dashed ? "5 4" : undefined}
                  className={edge.dashed ? "cp-dash-flow" : ""}
                />
                {/* Signal pulse dot at midpoint when connected to selected node */}
                {isActive && (
                  <circle
                    cx={midX}
                    cy={midY}
                    r="2.8"
                    fill={edge.color}
                    className="cp-pulse-soft"
                  />
                )}
                <rect
                  x={midX - 28}
                  y={midY - 8}
                  width="56"
                  height="14"
                  rx="2"
                  fill="#101411"
                  fillOpacity="0.92"
                />
                <text
                  x={midX}
                  y={midY + 2}
                  textAnchor="middle"
                  fill={isActive ? edge.color : "#849B83"}
                  fontSize="8"
                  fontFamily="monospace"
                >
                  {edge.label}
                </text>
              </g>
            );
          })}

          {/* Nodes */}
          {NODES.map((node) => {
            const selected = activeId === node.id;
            const strokeColor = selected
              ? "#C7F36B"
              : node.kind === "repo"
              ? "#55D9C5"
              : "#38443A";
            const tagColor =
              node.kind === "repo"
                ? "#C7F36B"
                : node.kind === "gate"
                ? "#C7F36B"
                : node.kind === "module"
                ? "#55D9C5"
                : "#E8A85B";

            return (
              <g
                key={node.id}
                onMouseEnter={() => setActiveId(node.id)}
                onClick={() => setActiveId(node.id)}
                className="cursor-pointer"
              >
                <rect
                  x={node.x}
                  y={node.y}
                  width={node.w}
                  height={node.h}
                  rx="4"
                  fill={selected ? "#1F2821" : "#161C18"}
                  stroke={strokeColor}
                  strokeWidth={selected ? 1.75 : 1}
                />
                {/* Left accent rail */}
                <rect
                  x={node.x}
                  y={node.y}
                  width="3"
                  height={node.h}
                  fill={tagColor}
                />
                <text
                  x={node.x + 11}
                  y={node.y + 15}
                  fill={tagColor}
                  fontSize="7.5"
                  fontFamily="monospace"
                  fontWeight="600"
                >
                  {node.tag}
                </text>
                <text
                  x={node.x + 11}
                  y={node.y + 31}
                  fill="#F4F4EC"
                  fontSize="10.5"
                  fontFamily="monospace"
                  fontWeight="700"
                >
                  {node.label}
                </text>
                <text
                  x={node.x + 11}
                  y={node.y + 44}
                  fill="#A5ADA2"
                  fontSize="8.5"
                  fontFamily="sans-serif"
                >
                  {node.sub}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Selected Node Technical Annotation Inspector */}
      <div className="flex flex-col justify-between gap-3 border-t border-[var(--cp-border)] bg-[var(--cp-bg-elevated)] px-4 py-3 sm:flex-row sm:items-center">
        <div className="min-w-0">
          <div className="flex items-center gap-2 font-mono text-[10px]">
            <span className="font-bold text-[#C7F36B]">{activeNode.label}</span>
            <span className="text-[var(--cp-text-muted)]">·</span>
            <span className="text-[#55D9C5]">{activeNode.citation}</span>
          </div>
          <p className="mt-0.5 text-xs text-[var(--cp-text-secondary)]">{activeNode.detail}</p>
        </div>
        <button
          type="button"
          onClick={() => onJumpToTab(activeNode.targetTab)}
          className="cp-btn-secondary inline-flex shrink-0 items-center gap-1.5 px-3 py-1.5 font-mono text-[11px]"
        >
          <span>Inspect Module</span>
          <ArrowUpRight className="h-3.5 w-3.5 text-[#C7F36B]" />
        </button>
      </div>
    </div>
  );
}
