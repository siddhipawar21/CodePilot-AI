"use client";

import React, { useState } from "react";
import {
  GitBranch,
  Search,
  ShieldCheck,
  FlaskConical,
  ArrowRight,
  Layers,
  BookOpen,
  Code2,
  RefreshCw,
  Sun,
  Moon,
  Bot,
  GitCommit,
  Bug,
  ShieldAlert,
  ArrowUpRight,
  Lock,
} from "lucide-react";
import BrandLogo from "@/components/ui/BrandLogo";
import { useTheme } from "@/components/ui/ThemeProvider";
import HeroIntelligenceGraph from "./HeroIntelligenceGraph";

interface LandingViewProps {
  onAnalyzeRepo: (url: string) => Promise<void>;
  onEnterWorkspace: (initialTab?: string) => void;
  analyzing: boolean;
  backendHealthy: boolean;
  indexedCount: number;
}

const PRESET_REPOS = [
  { label: "codepilot-ai/codepilot-ai", url: "https://github.com/codepilot-ai/codepilot-ai" },
  { label: "pallets/click", url: "https://github.com/pallets/click" },
  { label: "octocat/Hello-World", url: "https://github.com/octocat/Hello-World" },
];

const CAPABILITY_MATRIX = [
  {
    index: "01",
    title: "Repository Intelligence",
    subtitle: "HYBRID RAG + CITATION VERIFIER",
    desc: "Multi-language Tree-sitter AST chunking fused with Qdrant semantic vectors and BM25 lexical lookup. Every architectural or code claim cites exact verified file paths and line ranges.",
    icon: Code2,
    accent: "#55D9C5",
    tab: "chat",
  },
  {
    index: "02",
    title: "Architecture Explorer",
    subtitle: "CONFIRMED VS INFERRED GRAPHS",
    desc: "Interactive dependency graphs mapping module imports, function calls, class inheritance, REST endpoints, frontend-to-backend HTTP matches, SQLAlchemy ForeignKeys, and DFS circular dependencies.",
    icon: Layers,
    accent: "#C7F36B",
    tab: "architecture",
  },
  {
    index: "03",
    title: "Change Intelligence",
    subtitle: "DETERMINISTIC 100-PT RISK ENGINE",
    desc: "Analyzes commits, branch diffs, PRs, and working-tree modifications for AST symbol mutations, multi-hop blast radius, differential bugs, TestForge regression targets, and doc drift.",
    icon: GitCommit,
    accent: "#E8A85B",
    tab: "change_intelligence",
  },
  {
    index: "04",
    title: "AI Security Auditor & Bug Detective",
    subtitle: "12 DETERMINISTIC VULNERABILITY RULES",
    desc: "Scans source code, configs, and pinned dependencies for SQLi, XSS, command injection, unsafe deserialization, auth flaws, and hardcoded secrets—strictly redacting every secret value.",
    icon: ShieldAlert,
    accent: "#E86B6B",
    tab: "security",
  },
  {
    index: "05",
    title: "TestForge AI 2.0",
    subtitle: "SHA-256 GATED ISOLATED RUNNER",
    desc: "Identifies untested functions, generates unit, integration, and regression suites, requires cryptographic developer approval before execution, and diagnoses failures across 8 root-cause modes.",
    icon: FlaskConical,
    accent: "#55D9C5",
    tab: "testforge",
  },
  {
    index: "06",
    title: "CodePilot Agent Mode + MCP",
    subtitle: "AUTONOMOUS PLANNING · HUMAN APPROVAL",
    desc: "Describe a coding task in natural language. CodePilot retrieves context, drafts a step-by-step plan and unified diff, runs pre-flight audits, tests approved patches in a sandbox, and queues an MCP PR.",
    icon: Bot,
    accent: "#C7F36B",
    tab: "agent",
  },
];

export default function LandingView({
  onAnalyzeRepo,
  onEnterWorkspace,
  analyzing,
  backendHealthy,
  indexedCount,
}: LandingViewProps) {
  const [repoUrl, setRepoUrl] = useState("https://github.com/codepilot-ai/codepilot-ai");
  const [urlError, setUrlError] = useState("");
  const { theme, toggleTheme } = useTheme();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setUrlError("");
    const cleaned = repoUrl.trim();
    if (!cleaned.startsWith("https://github.com/") && !cleaned.startsWith("local://")) {
      setUrlError("Enter a valid GitHub repository URL: https://github.com/<owner>/<repo>");
      return;
    }
    try {
      await onAnalyzeRepo(cleaned);
    } catch (err: any) {
      setUrlError(err.message || "Repository analysis failed.");
    }
  };

  return (
    <div className="min-h-screen bg-[var(--cp-bg)] text-[var(--cp-text)]">
      {/* Sticky Precision Header */}
      <header className="sticky top-0 z-30 border-b border-[var(--cp-border)] bg-[var(--cp-bg)]/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          <BrandLogo subtitle="Intelligence Layer" />

          <nav className="hidden items-center gap-7 font-mono text-[11px] uppercase tracking-[0.12em] text-[var(--cp-text-secondary)] md:flex">
            <a href="#capabilities" className="transition hover:text-[var(--cp-text)]">
              Capabilities
            </a>
            <a href="#pipeline" className="transition hover:text-[var(--cp-text)]">
              Pipeline
            </a>
            <a href="#agent-mode" className="transition hover:text-[var(--cp-text)]">
              Agent Mode
            </a>
            <a href="#governance" className="transition hover:text-[var(--cp-text)]">
              Governance
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            <div className="hidden items-center gap-2 rounded-[4px] border border-[var(--cp-border)] bg-[var(--cp-bg-elevated)] px-2.5 py-1.5 font-mono text-[10px] text-[var(--cp-text-secondary)] lg:flex">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  backendHealthy ? "bg-[#C7F36B]" : "bg-[#E8A85B]"
                }`}
              />
              <span>{backendHealthy ? `ONLINE · ${indexedCount} REPOS` : "CONNECTING"}</span>
            </div>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle dark and light theme"
              className="cp-btn-secondary flex h-8 w-8 items-center justify-center"
            >
              {theme === "dark" ? (
                <Sun className="h-3.5 w-3.5 text-[#E8A85B]" />
              ) : (
                <Moon className="h-3.5 w-3.5 text-[#171C17]" />
              )}
            </button>

            <button
              type="button"
              onClick={() => onEnterWorkspace("overview")}
              className="cp-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
            >
              <span>Command Center</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </header>

      {/* Hero Section — Editorial Asymmetric 12-Column Split */}
      <section className="cp-grid-bg relative border-b border-[var(--cp-border)]">
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-10 px-5 py-14 sm:px-8 lg:grid-cols-12 lg:py-20">
          {/* Left 6 Columns: Editorial Statement + Functional Repository Analyzer */}
          <div className="cp-animate-fade-up space-y-6 lg:col-span-6">
            <div className="inline-flex items-center gap-2.5 border border-[var(--cp-border)] bg-[var(--cp-bg-elevated)] px-3 py-1 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--cp-text-secondary)]">
              <span className="h-1.5 w-1.5 bg-[#C7F36B]" />
              <span>CODEPILOT — THE INTELLIGENCE LAYER FOR SOFTWARE ENGINEERING</span>
            </div>

            <h1 className="font-display text-4xl font-bold leading-[1.04] tracking-tight text-[var(--cp-text)] sm:text-5xl lg:text-[56px]">
              Your Entire Codebase.
              <br />
              <span className="inline-block border-b-2 border-[#C7F36B] pb-1">
                Finally Understood.
              </span>
            </h1>

            <p className="max-w-xl text-sm leading-relaxed text-[var(--cp-text-secondary)] sm:text-base">
              An intelligent engineering companion that understands repositories, traces
              dependencies, detects bugs, generates tests, and helps developers ship changes with
              confidence.
            </p>

            {/* Functional Repository URL Ingestion Form */}
            <form
              onSubmit={handleSubmit}
              className="cp-panel space-y-3 p-3.5"
            >
              <div className="flex flex-col gap-2.5 sm:flex-row">
                <div className="relative flex-1">
                  <GitBranch className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--cp-text-muted)]" />
                  <input
                    type="text"
                    value={repoUrl}
                    onChange={(e) => setRepoUrl(e.target.value)}
                    placeholder="https://github.com/owner/repository"
                    aria-label="GitHub repository URL"
                    className="w-full rounded-[4px] border border-[var(--cp-border)] bg-[var(--cp-bg)] py-2.5 pl-9 pr-3 font-mono text-xs text-[var(--cp-text)] placeholder-[var(--cp-text-muted)] focus:border-[#C7F36B] focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  disabled={analyzing}
                  className="cp-btn-primary inline-flex items-center justify-center gap-2 px-5 py-2.5 text-xs disabled:opacity-60"
                >
                  {analyzing ? (
                    <>
                      <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      <span>Indexing...</span>
                    </>
                  ) : (
                    <>
                      <Search className="h-3.5 w-3.5" />
                      <span>Analyze a Repository</span>
                    </>
                  )}
                </button>
              </div>

              {urlError && (
                <p className="font-mono text-[11px] text-[#E86B6B]">{urlError}</p>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--cp-border-subtle)] pt-2.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono text-[10px] uppercase text-[var(--cp-text-muted)]">
                    Targets:
                  </span>
                  {PRESET_REPOS.map((preset) => (
                    <button
                      key={preset.url}
                      type="button"
                      onClick={() => setRepoUrl(preset.url)}
                      className="rounded-[3px] border border-[var(--cp-border)] bg-[var(--cp-bg)] px-2 py-0.5 font-mono text-[10px] text-[var(--cp-text-secondary)] transition hover:border-[#C7F36B] hover:text-[var(--cp-text)]"
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>

                <button
                  type="button"
                  onClick={() => onEnterWorkspace("overview")}
                  className="inline-flex items-center gap-1 font-mono text-[11px] font-medium text-[#55D9C5] hover:underline"
                >
                  <span>Explore the Platform</span>
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </form>

            {/* Compact Verified Architecture Specs Strip */}
            <div className="grid grid-cols-3 gap-3 border-t border-[var(--cp-border)] pt-5">
              <div>
                <div className="font-mono text-lg font-bold text-[var(--cp-text)]">10 Langs</div>
                <div className="font-mono text-[10px] uppercase text-[var(--cp-text-muted)]">
                  Tree-sitter AST
                </div>
              </div>
              <div>
                <div className="font-mono text-lg font-bold text-[var(--cp-text)]">SHA-256</div>
                <div className="font-mono text-[10px] uppercase text-[var(--cp-text-muted)]">
                  Human Approval Gate
                </div>
              </div>
              <div>
                <div className="font-mono text-lg font-bold text-[var(--cp-text)]">100% Cited</div>
                <div className="font-mono text-[10px] uppercase text-[var(--cp-text-muted)]">
                  Line-Verified RAG
                </div>
              </div>
            </div>
          </div>

          {/* Right 6 Columns: Interactive Software Intelligence Visualization */}
          <div className="lg:col-span-6">
            <HeroIntelligenceGraph
              backendHealthy={backendHealthy}
              indexedCount={indexedCount}
              onJumpToTab={(tab) => onEnterWorkspace(tab)}
            />
          </div>
        </div>
      </section>

      {/* Border-Separated Editorial Capabilities Matrix */}
      <section id="capabilities" className="border-b border-[var(--cp-border)] bg-[var(--cp-bg)] py-16">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="flex flex-col justify-between gap-4 border-b border-[var(--cp-border)] pb-6 md:flex-row md:items-end">
            <div>
              <div className="cp-kicker">01 // PLATFORM ARCHITECTURE</div>
              <h2 className="mt-2 font-display text-2xl font-bold tracking-tight text-[var(--cp-text)] sm:text-3xl">
                Six Integrated Intelligence Engines. One Workstation.
              </h2>
            </div>
            <p className="max-w-md text-xs leading-relaxed text-[var(--cp-text-secondary)]">
              Every module shares a single verified AST symbol registry, Qdrant semantic index,
              and cryptographic human-approval model.
            </p>
          </div>

          <div className="mt-0 grid grid-cols-1 divide-y divide-[var(--cp-border)] border-x border-b border-[var(--cp-border)] md:grid-cols-2 md:divide-y-0 lg:grid-cols-3">
            {CAPABILITY_MATRIX.map((cap, idx) => {
              const Icon = cap.icon;
              return (
                <button
                  key={cap.index}
                  type="button"
                  onClick={() => onEnterWorkspace(cap.tab)}
                  className={`group flex flex-col justify-between bg-[var(--cp-bg)] p-6 text-left transition hover:bg-[var(--cp-bg-elevated)] ${
                    idx % 3 !== 2 ? "lg:border-r lg:border-[var(--cp-border)]" : ""
                  } ${idx < 3 ? "lg:border-b lg:border-[var(--cp-border)]" : ""}`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-[10px] font-semibold tracking-[0.14em] text-[var(--cp-text-muted)]">
                        {cap.index} {"//"} {cap.subtitle}
                      </span>
                      <Icon className="h-4 w-4 shrink-0" style={{ color: cap.accent }} />
                    </div>
                    <h3 className="mt-4 font-display text-lg font-semibold text-[var(--cp-text)] group-hover:text-[#C7F36B]">
                      {cap.title}
                    </h3>
                    <p className="mt-2 text-xs leading-relaxed text-[var(--cp-text-secondary)]">
                      {cap.desc}
                    </p>
                  </div>

                  <div className="mt-5 inline-flex items-center gap-1.5 font-mono text-[11px] text-[var(--cp-text-muted)] transition group-hover:text-[var(--cp-text)]">
                    <span>Open Module</span>
                    <ArrowUpRight className="h-3.5 w-3.5 text-[#C7F36B]" />
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {/* Technical Execution Pipeline Strip */}
      <section id="pipeline" className="border-b border-[var(--cp-border)] bg-[var(--cp-bg-elevated)]/60 py-16">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="cp-kicker">02 // END-TO-END WORKFLOW</div>
          <h2 className="mt-2 font-display text-2xl font-bold tracking-tight text-[var(--cp-text)] sm:text-3xl">
            Understand → Analyze → Detect → Build → Test → Improve
          </h2>

          <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                step: "STEP 01",
                title: "Ingest & Parse AST",
                detail:
                  "Validates repository URL, excludes secrets & binaries, parses Tree-sitter ASTs across 10 languages, and persists exact symbol line bounds.",
              },
              {
                step: "STEP 02",
                title: "Map Dependencies & Risks",
                detail:
                  "Constructs confirmed import graphs, API maps, DB ForeignKeys, circular dependency alerts, and 100-point deterministic change risk scores.",
              },
              {
                step: "STEP 03",
                title: "Plan & Propose Patches",
                detail:
                  "CodePilot Agent Mode retrieves grounded context, drafts multi-file unified diffs, and runs pre-flight Security Auditor, Bug Detective, and Code Review.",
              },
              {
                step: "STEP 04",
                title: "Approve, Test & Queue PR",
                detail:
                  "Applies SHA-256 approved patches strictly inside an isolated workspace, runs approved TestForge suites, and queues an MCP PR proposal.",
              },
            ].map((item) => (
              <div key={item.step} className="cp-panel p-5">
                <div className="font-mono text-[10px] font-bold tracking-[0.14em] text-[#C7F36B]">
                  {item.step}
                </div>
                <h3 className="mt-2 font-display text-base font-semibold text-[var(--cp-text)]">
                  {item.title}
                </h3>
                <p className="mt-2 text-xs leading-relaxed text-[var(--cp-text-secondary)]">
                  {item.detail}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Signature Feature Split: Agent Mode & Governance */}
      <section id="agent-mode" className="border-b border-[var(--cp-border)] bg-[var(--cp-bg)] py-16">
        <div className="mx-auto grid max-w-7xl grid-cols-1 gap-6 px-5 sm:px-8 lg:grid-cols-12">
          <div className="cp-panel flex flex-col justify-between p-7 lg:col-span-7">
            <div>
              <div className="flex items-center gap-2 font-mono text-[10px] font-bold uppercase tracking-[0.14em] text-[#C7F36B]">
                <Bot className="h-3.5 w-3.5" />
                <span>03 // SIGNATURE WORKFLOW · CODEPILOT AGENT MODE</span>
              </div>
              <h2 className="mt-3 font-display text-2xl font-bold text-[var(--cp-text)]">
                Describe the Engineering Task. Review Every Diff Before Execution.
              </h2>
              <p className="mt-2.5 text-xs leading-relaxed text-[var(--cp-text-secondary)] sm:text-sm">
                Whether fixing a security flaw, adding regression tests, or introducing a new
                OAuth integration, Agent Mode coordinates RAG retrieval, architecture impact,
                unified diffs, isolated TestForge verification, and MCP pull requests under strict
                human control.
              </p>

              <div className="mt-5 rounded-[4px] border border-[var(--cp-border)] bg-[#0C100D] p-4 font-mono text-[11px] text-[#A5ADA2]">
                <div className="text-[#55D9C5]">$ codepilot agent --repo active</div>
                <div className="mt-1 text-[#F4F4EC]">
                  &gt; &ldquo;Fix the identified issue and add regression tests.&rdquo;
                </div>
                <div className="mt-2 text-[#849B83]">
                  [1/5] RAG context retrieved · Architecture blast radius checked
                </div>
                <div className="text-[#849B83]">
                  [2/5] Pre-flight Security &amp; Bug gate passed · Unified diff ready
                </div>
                <div className="text-[#C7F36B]">
                  [3/5] Awaiting developer SHA-256 patch approval before sandbox apply...
                </div>
              </div>
            </div>

            <div className="mt-6 flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => onEnterWorkspace("agent")}
                className="cp-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs"
              >
                <span>Launch CodePilot Agent</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => onEnterWorkspace("onboarding")}
                className="cp-btn-secondary inline-flex items-center gap-2 px-4 py-2 text-xs"
              >
                <BookOpen className="h-3.5 w-3.5 text-[#55D9C5]" />
                <span>Developer Onboarding</span>
              </button>
            </div>
          </div>

          {/* Governance & Trust Panel */}
          <div id="governance" className="cp-panel flex flex-col justify-between p-7 lg:col-span-5">
            <div>
              <div className="flex items-center gap-2 font-mono text-[10px] font-bold uppercase tracking-[0.14em] text-[#55D9C5]">
                <Lock className="h-3.5 w-3.5" />
                <span>04 // SECURITY &amp; GOVERNANCE</span>
              </div>
              <h3 className="mt-3 font-display text-xl font-bold text-[var(--cp-text)]">
                Built for Real Engineering Trust
              </h3>
              <ul className="mt-4 space-y-3 text-xs text-[var(--cp-text-secondary)]">
                {[
                  "Zero autonomous pushes, merges, or production file overwrites.",
                  "SHA-256 content hashes bind every patch and test approval—tampering returns HTTP 403.",
                  "Detected secrets are automatically redacted across Security Auditor, logs, and APIs.",
                  "Confirmed AST dependencies are visually separated from inferred layer relationships.",
                  "Honest abstention whenever requested details do not exist in the indexed repository.",
                ].map((rule, idx) => (
                  <li key={idx} className="flex items-start gap-2.5">
                    <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#C7F36B]" />
                    <span>{rule}</span>
                  </li>
                ))}
              </ul>
            </div>

            <button
              type="button"
              onClick={() => onEnterWorkspace("github_actions")}
              className="cp-btn-secondary mt-6 inline-flex w-full items-center justify-center gap-2 px-4 py-2 text-xs"
            >
              <span>Inspect MCP Approval Queue</span>
              <ArrowUpRight className="h-3.5 w-3.5 text-[#C7F36B]" />
            </button>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-[var(--cp-bg)] py-8">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-5 sm:flex-row sm:px-8">
          <BrandLogo subtitle="Understand · Build · Test · Improve" />
          <div className="font-mono text-[11px] text-[var(--cp-text-muted)]">
            CodePilot AI · The Intelligence Layer for Software Engineering
          </div>
        </div>
      </footer>
    </div>
  );
}
