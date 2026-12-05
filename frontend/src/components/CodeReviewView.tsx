"use client";

import React, { useState, useEffect, useCallback } from "react";
import {
  GitPullRequest,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  FileCode,
  GitCommit,
  Copy,
  Check,
  Play,
  RefreshCw,
  Terminal,
  Activity,
  Layers,
  Sparkles,
  ArrowRight,
  Filter,
  ExternalLink,
  ShieldAlert,
  Sliders,
  History,
  Lock,
} from "lucide-react";
import { api } from "@/lib/api";

interface CodeReviewViewProps {
  repositoryId: number;
  repositoryName: string;
  onInspectFile: (filePath: string, startLine?: number, endLine?: number) => void;
  onNavigateToMcpApprovals?: () => void;
}

const PRESET_DIFFS = [
  {
    label: "Security Fix: Unparameterized SQL Injection & Mutable Default",
    diff: `diff --git a/src/orders.py b/src/orders.py
index e69de29..b14e9f1 100644
--- a/src/orders.py
+++ b/src/orders.py
@@ -10,7 +10,7 @@ class OrderProcessor:
-    def process(self, items=[]):
+    def process(self, items=None):
+        items = items if items is not None else []
-        cursor.execute(f"SELECT * FROM orders WHERE id = '{order_id}'")
+        cursor.execute("SELECT * FROM orders WHERE id = :id", {"id": order_id})
`,
  },
  {
    label: "TypeScript Bug: Loose Equality & Swallowed Rejection",
    diff: `diff --git a/src/auth.ts b/src/auth.ts
index abcdef1..1234567 100644
--- a/src/auth.ts
+++ b/src/auth.ts
@@ -15,8 +15,8 @@ export class TokenValidator {
-        if (role == 'admin') {
+        if (role === 'admin') {
             try {
                 await verify();
-            } catch (err) {}
+            } catch (err) { logger.error("Auth verification failed", err); throw err; }
         }
`,
  },
  {
    label: "Memory Safety: Unsafe sprintf Buffer Overflow in C",
    diff: `diff --git a/engine/logger.c b/engine/logger.c
index a1b2c3d..d4e5f6a 100644
--- a/engine/logger.c
+++ b/engine/logger.c
@@ -25,4 +25,4 @@ void log_event(const char *msg) {
     char buf[64];
-    sprintf(buf, "Event: %s", msg);
+    snprintf(buf, sizeof(buf), "Event: %s", msg);
`,
  },
];

export default function CodeReviewView({
  repositoryId,
  repositoryName,
  onInspectFile,
  onNavigateToMcpApprovals,
}: CodeReviewViewProps) {
  // Mode selection: file, files, diff, pr
  const [reviewMode, setReviewMode] = useState<"file" | "files" | "diff" | "pr">("file");

  // Inputs
  const [filePath, setFilePath] = useState("src/click/core.py");
  const [multiFilePaths, setMultiFilePaths] = useState("src/click/core.py\nsrc/click/parser.py");
  const [diffText, setDiffText] = useState(PRESET_DIFFS[0].diff);
  const [prNumber, setPrNumber] = useState("42");

  // State
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [reviewResult, setReviewResult] = useState<any>(null);
  const [availableFiles, setAvailableFiles] = useState<string[]>([]);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Filters
  const [severityFilter, setSeverityFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");

  // Automated PR Generator Modal
  const [prModalOpen, setPrModalOpen] = useState(false);
  const [generatingPR, setGeneratingPR] = useState(false);
  const [prTitle, setPrTitle] = useState("");
  const [prResult, setPrResult] = useState<any>(null);
  const [selectedCommentsForPR, setSelectedCommentsForPR] = useState<Set<string>>(new Set());

  // History tab
  const [activeSubTab, setActiveSubTab] = useState<"review" | "history">("review");
  const [historyList, setHistoryList] = useState<any[]>([]);

  const loadHistory = useCallback(() => {
    if (!repositoryId) return;
    api
      .getCodeReviewHistory(repositoryId, 10)
      .then((res) => {
        setHistoryList(res.history || []);
      })
      .catch(() => {});
  }, [repositoryId]);

  useEffect(() => {
    if (!repositoryId) return;
    // Load files
    api
      .listRepositoryFiles(repositoryId)
      .then((res: { files?: any[] }) => {
        const paths = (res.files || []).map((f: any) => f.file_path);
        setAvailableFiles(paths);
        if (paths.length > 0 && !paths.includes("src/click/core.py")) {
          setFilePath((prev) => (prev === "src/click/core.py" ? paths[0] : prev));
          setMultiFilePaths(paths.slice(0, 3).join("\n"));
        }
      })
      .catch(() => {});

    // Load history
    loadHistory();
  }, [repositoryId, loadHistory]);

  const handleRunReview = async () => {
    if (!repositoryId) return;
    setLoading(true);
    setErrorMsg("");
    setPrResult(null);

    try {
      let payload: any = { repository_id: repositoryId, mode: reviewMode };

      if (reviewMode === "file") {
        if (!filePath.trim()) throw new Error("Please specify a file path to review.");
        payload.file_path = filePath.trim();
      } else if (reviewMode === "files") {
        const paths = multiFilePaths
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean);
        if (paths.length === 0) throw new Error("Please specify at least one file path.");
        payload.file_paths = paths;
      } else if (reviewMode === "diff") {
        if (!diffText.trim()) throw new Error("Please supply a valid Git unified diff.");
        payload.diff_text = diffText;
        payload.diff_name = "Working Tree Unified Diff";
      } else if (reviewMode === "pr") {
        const num = parseInt(prNumber, 10);
        if (isNaN(num)) throw new Error("Please enter a valid PR number.");
        payload.pr_number = num;
      }

      const res = await api.conductCodeReview(payload);
      setReviewResult(res);
      // Pre-select title for PR
      setPrTitle(`fix: address code review findings in ${res.target_summary}`);
      loadHistory();
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to conduct code review.");
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleGeneratePRProposal = async () => {
    if (!repositoryId || !reviewResult) return;
    setGeneratingPR(true);
    try {
      const targetFiles = reviewResult.reviewed_files || [filePath];
      const res = await api.generateCodeReviewPR({
        repository_id: repositoryId,
        title: prTitle || `fix: address code review findings in ${reviewResult.target_summary}`,
        target_files: targetFiles,
        comments_to_fix: Array.from(selectedCommentsForPR),
      });
      setPrResult(res);
    } catch (err: any) {
      alert(`Error generating PR proposal: ${err.message}`);
    } finally {
      setGeneratingPR(false);
    }
  };

  const filteredComments = (reviewResult?.comments || []).filter((c: any) => {
    if (severityFilter !== "all" && c.severity !== severityFilter) return false;
    if (categoryFilter !== "all" && c.category !== categoryFilter) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      return (
        c.title.toLowerCase().includes(q) ||
        c.explanation.toLowerCase().includes(q) ||
        c.file_path.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const getVerdictBadge = (verdict: string) => {
    switch (verdict?.toLowerCase()) {
      case "changes_requested":
        return (
          <span className="flex items-center gap-1.5 rounded-full border border-rose-500/30 bg-rose-500/10 px-3 py-1 text-xs font-bold text-rose-400">
            <ShieldAlert className="h-3.5 w-3.5" />
            CHANGES REQUESTED
          </span>
        );
      case "approved_with_suggestions":
        return (
          <span className="flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs font-bold text-amber-400">
            <AlertTriangle className="h-3.5 w-3.5" />
            APPROVED WITH SUGGESTIONS
          </span>
        );
      case "approved":
      default:
        return (
          <span className="flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-bold text-emerald-400">
            <CheckCircle2 className="h-3.5 w-3.5" />
            APPROVED
          </span>
        );
    }
  };

  const getSeverityBadge = (severity: string) => {
    switch (severity?.toLowerCase()) {
      case "critical":
        return (
          <span className="rounded-md border border-rose-500/40 bg-rose-500/20 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-rose-300">
            Critical
          </span>
        );
      case "high":
        return (
          <span className="rounded-md border border-amber-500/40 bg-amber-500/20 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-300">
            High
          </span>
        );
      case "medium":
        return (
          <span className="rounded-md border border-yellow-500/40 bg-yellow-500/20 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-yellow-300">
            Medium
          </span>
        );
      case "low":
        return (
          <span className="rounded-md border border-blue-500/40 bg-blue-500/20 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-blue-300">
            Low
          </span>
        );
      default:
        return (
          <span className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Info
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header Card */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-[#111827] p-6">
        <div>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#6366F1] to-[#EC4899] shadow-md shadow-indigo-500/20">
              <GitPullRequest className="h-5 w-5 text-white" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-white">
                Intelligent Code Review Agent & Automated PR Generator
              </h2>
              <p className="mt-0.5 text-xs text-[#94A3B8]">
                Deep multi-language semantic code reviews with exact line citations, polyglot defect
                detection, and human-gated PR synthesis.
              </p>
            </div>
          </div>
        </div>

        {/* Sub-tabs: Reviewer vs History */}
        <div className="flex items-center rounded-xl border border-slate-800 bg-[#0B1020] p-1">
          <button
            onClick={() => setActiveSubTab("review")}
            className={`flex items-center gap-2 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
              activeSubTab === "review"
                ? "bg-[#6366F1] text-white shadow"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Sliders className="h-3.5 w-3.5" />
            Review Studio
          </button>
          <button
            onClick={() => {
              setActiveSubTab("history");
              loadHistory();
            }}
            className={`flex items-center gap-2 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
              activeSubTab === "history"
                ? "bg-[#6366F1] text-white shadow"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <History className="h-3.5 w-3.5" />
            Review Audit Log ({historyList.length})
          </button>
        </div>
      </div>

      {activeSubTab === "review" ? (
        <>
          {/* Mode Configuration & Controls */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            {/* Left 2 Cols: Setup & Review Target */}
            <div className="space-y-4 rounded-2xl border border-slate-800 bg-[#111827] p-5 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                  Select Scope of Code Review
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {[
                    { id: "file", label: "Single File" },
                    { id: "files", label: "Multi-File Set" },
                    { id: "diff", label: "Git Unified Diff" },
                    { id: "pr", label: "GitHub PR" },
                  ].map((m) => (
                    <button
                      key={m.id}
                      onClick={() => setReviewMode(m.id as any)}
                      className={`rounded-lg px-3 py-1 font-mono text-xs font-bold transition ${
                        reviewMode === m.id
                          ? "bg-[#6366F1] text-white shadow-sm"
                          : "border border-slate-800 bg-[#0B1020] text-slate-400 hover:text-white"
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Mode A: Single File */}
              {reviewMode === "file" && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-slate-300">
                      Target File to Review
                    </label>
                    <span className="text-[11px] text-slate-500">
                      {availableFiles.length} indexed files in repository
                    </span>
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={filePath}
                      onChange={(e) => setFilePath(e.target.value)}
                      placeholder="e.g. src/click/core.py"
                      className="flex-1 rounded-xl border border-slate-700 bg-[#0B1020] px-3.5 py-2 font-mono text-xs text-white placeholder-slate-500 focus:border-[#6366F1] focus:outline-none"
                    />
                    {availableFiles.length > 0 && (
                      <select
                        onChange={(e) => e.target.value && setFilePath(e.target.value)}
                        value=""
                        className="rounded-xl border border-slate-700 bg-[#0B1020] px-3 py-2 text-xs text-slate-300 focus:border-[#6366F1] focus:outline-none"
                      >
                        <option value="">Quick Pick File...</option>
                        {availableFiles.slice(0, 40).map((f) => (
                          <option key={f} value={f}>
                            {f}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                </div>
              )}

              {/* Mode B: Multi-File */}
              {reviewMode === "files" && (
                <div className="space-y-2">
                  <label className="text-xs font-semibold text-slate-300">
                    Target File Paths (one per line)
                  </label>
                  <textarea
                    rows={4}
                    value={multiFilePaths}
                    onChange={(e) => setMultiFilePaths(e.target.value)}
                    className="w-full rounded-xl border border-slate-700 bg-[#0B1020] p-3 font-mono text-xs text-white placeholder-slate-500 focus:border-[#6366F1] focus:outline-none"
                    placeholder="src/file1.py&#10;src/file2.ts"
                  />
                </div>
              )}

              {/* Mode C: Git Diff */}
              {reviewMode === "diff" && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <label className="text-xs font-semibold text-slate-300">
                      Git Unified Diff Patch
                    </label>
                    <div className="flex flex-wrap gap-1">
                      {PRESET_DIFFS.map((p, idx) => (
                        <button
                          key={idx}
                          onClick={() => setDiffText(p.diff)}
                          className="rounded-md border border-slate-800 bg-[#0B1020] px-2 py-0.5 text-[10px] text-slate-400 hover:border-indigo-500 hover:text-white"
                        >
                          Preset {idx + 1}
                        </button>
                      ))}
                    </div>
                  </div>
                  <textarea
                    rows={6}
                    value={diffText}
                    onChange={(e) => setDiffText(e.target.value)}
                    className="w-full rounded-xl border border-slate-700 bg-[#0B1020] p-3 font-mono text-[11px] text-slate-200 placeholder-slate-500 focus:border-[#6366F1] focus:outline-none"
                    placeholder="diff --git a/... b/...&#10;--- a/file.py&#10;+++ b/file.py&#10;@@ -1,5 +1,5 @@"
                  />
                </div>
              )}

              {/* Mode D: GitHub PR */}
              {reviewMode === "pr" && (
                <div className="space-y-3">
                  <label className="text-xs font-semibold text-slate-300">
                    GitHub Pull Request Number
                  </label>
                  <div className="flex gap-2">
                    <span className="flex items-center rounded-xl border border-slate-700 bg-[#0B1020] px-3 font-mono text-xs text-slate-400">
                      #
                    </span>
                    <input
                      type="number"
                      value={prNumber}
                      onChange={(e) => setPrNumber(e.target.value)}
                      placeholder="e.g. 42"
                      className="w-32 rounded-xl border border-slate-700 bg-[#0B1020] px-3 py-2 font-mono text-xs text-white focus:border-[#6366F1] focus:outline-none"
                    />
                    <span className="flex items-center text-xs text-slate-400">
                      in <code className="ml-1 text-slate-300">{repositoryName}</code>
                    </span>
                  </div>
                </div>
              )}

              {errorMsg && (
                <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
                  {errorMsg}
                </div>
              )}

              <div className="flex items-center justify-between pt-2">
                <span className="text-[11px] text-slate-400">
                  Evaluates 9 defect categories with Tree-sitter & OpenAI Responses API
                </span>
                <button
                  onClick={handleRunReview}
                  disabled={loading}
                  className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#6366F1] to-[#06B6D4] px-5 py-2.5 text-xs font-bold text-white shadow-lg shadow-indigo-500/25 transition hover:opacity-90 disabled:opacity-50"
                >
                  <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
                  {loading ? "Conducting Code Review..." : "Execute Intelligent Review"}
                </button>
              </div>
            </div>

            {/* Right 1 Col: Quality Score & Verdict Summary */}
            <div className="space-y-4 rounded-2xl border border-slate-800 bg-[#111827] p-5">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                Review Quality Scorecard
              </span>

              {reviewResult ? (
                <div className="space-y-4">
                  <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#0B1020] p-4">
                    <div>
                      <div className="text-[11px] text-slate-400">Quality Score</div>
                      <div className="text-3xl font-black text-white">
                        {reviewResult.quality_score}
                        <span className="text-xs text-slate-500"> / 100</span>
                      </div>
                    </div>
                    {getVerdictBadge(reviewResult.verdict)}
                  </div>

                  <div className="grid grid-cols-2 gap-2 font-mono text-xs">
                    <div className="rounded-lg border border-slate-800 bg-[#0B1020] p-2.5">
                      <div className="text-[10px] text-slate-500">TOTAL FINDINGS</div>
                      <div className="mt-0.5 text-base font-bold text-white">
                        {reviewResult.total_comments}
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-[#0B1020] p-2.5">
                      <div className="text-[10px] text-slate-500">CRITICAL FLAWS</div>
                      <div className="mt-0.5 text-base font-bold text-rose-400">
                        {reviewResult.severity_counts?.critical || 0}
                      </div>
                    </div>
                  </div>

                  {/* Severity Breakdown */}
                  <div className="space-y-1.5 text-xs">
                    <div className="text-[11px] text-slate-400">Severity Breakdown:</div>
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(reviewResult.severity_counts || {}).map(([sev, cnt]) => (
                        <span
                          key={sev}
                          className="rounded-md border border-slate-800 bg-[#0B1020] px-2 py-1 text-[11px] text-slate-300"
                        >
                          {sev}: <strong className="text-white">{cnt as any}</strong>
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Automated PR Trigger Button */}
                  <button
                    onClick={() => setPrModalOpen(true)}
                    className="flex w-full items-center justify-center gap-2 rounded-xl border border-[#6366F1]/50 bg-[#6366F1]/10 px-4 py-2.5 text-xs font-bold text-[#6366F1] transition hover:bg-[#6366F1]/20"
                  >
                    <GitPullRequest className="h-4 w-4" />
                    Synthesize Automated PR Proposal
                  </button>
                </div>
              ) : (
                <div className="flex h-52 flex-col items-center justify-center text-center text-slate-500">
                  <ShieldCheck className="h-10 w-10 text-slate-600 mb-2" />
                  <p className="text-xs">
                    No active review session. Select a target file or diff and click &ldquo;Execute
                    Intelligent Review&rdquo;.
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* Review Comments Feed */}
          {reviewResult && (
            <div className="space-y-4 rounded-2xl border border-slate-800 bg-[#111827] p-6">
              {/* Filter & Search Bar */}
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-bold text-white">
                    Review Comments & Defect Findings ({filteredComments.length})
                  </h3>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {/* Search */}
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search findings..."
                    className="rounded-lg border border-slate-800 bg-[#0B1020] px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                  />

                  {/* Severity filter */}
                  <select
                    value={severityFilter}
                    onChange={(e) => setSeverityFilter(e.target.value)}
                    className="rounded-lg border border-slate-800 bg-[#0B1020] px-2.5 py-1.5 text-xs text-slate-300 focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="all">All Severities</option>
                    <option value="critical">Critical</option>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                    <option value="info">Info</option>
                  </select>

                  {/* Category filter */}
                  <select
                    value={categoryFilter}
                    onChange={(e) => setCategoryFilter(e.target.value)}
                    className="rounded-lg border border-slate-800 bg-[#0B1020] px-2.5 py-1.5 text-xs text-slate-300 focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="all">All Categories</option>
                    <option value="security">Security</option>
                    <option value="logical_bug">Logical Bug</option>
                    <option value="error_handling">Error Handling</option>
                    <option value="performance">Performance</option>
                    <option value="complexity">Complexity</option>
                    <option value="missing_test">Missing Test</option>
                    <option value="maintainability">Maintainability</option>
                  </select>
                </div>
              </div>

              {/* Comments List */}
              <div className="space-y-4">
                {filteredComments.map((comment: any) => (
                  <div
                    key={comment.comment_id}
                    className="rounded-xl border border-slate-800 bg-[#0B1020] p-4 transition hover:border-slate-700"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/60 pb-2.5">
                      <div className="flex items-center gap-2">
                        {getSeverityBadge(comment.severity)}
                        <span className="rounded-md bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-[#06B6D4]">
                          {comment.category}
                        </span>
                        <span className="font-mono text-xs font-bold text-white">
                          {comment.title}
                        </span>
                      </div>

                      {/* Source Location Citation */}
                      <button
                        onClick={() =>
                          onInspectFile(comment.file_path, comment.start_line, comment.end_line)
                        }
                        className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#111827] px-2.5 py-1 font-mono text-xs text-indigo-400 hover:border-indigo-500 hover:text-indigo-300"
                      >
                        <FileCode className="h-3.5 w-3.5" />
                        <span>
                          {comment.file_path}:{comment.start_line}
                          {comment.end_line > comment.start_line ? `-${comment.end_line}` : ""}
                        </span>
                        <ExternalLink className="h-3 w-3" />
                      </button>
                    </div>

                    {/* Explanation */}
                    <p className="mt-3 text-xs leading-relaxed text-slate-300">
                      {comment.explanation}
                    </p>

                    {/* Reproduction scenario */}
                    {comment.reproduction_scenario && (
                      <div className="mt-2.5 rounded-lg border border-slate-800/80 bg-[#111827]/70 p-2.5 text-[11px] text-slate-400">
                        <strong className="text-slate-300">Reproduction Scenario: </strong>
                        {comment.reproduction_scenario}
                      </div>
                    )}

                    {/* Suggested Improvement & Diff */}
                    <div className="mt-3 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-semibold text-emerald-400">
                          Suggested Improvement:
                        </span>
                        {comment.suggested_diff && (
                          <button
                            onClick={() => handleCopy(comment.suggested_diff, comment.comment_id)}
                            className="flex items-center gap-1 text-[11px] text-slate-400 hover:text-white"
                          >
                            {copiedId === comment.comment_id ? (
                              <Check className="h-3 w-3 text-emerald-400" />
                            ) : (
                              <Copy className="h-3 w-3" />
                            )}
                            {copiedId === comment.comment_id ? "Copied Diff" : "Copy Diff"}
                          </button>
                        )}
                      </div>
                      <p className="text-xs text-slate-300">{comment.suggested_improvement}</p>

                      {comment.suggested_diff && (
                        <pre className="overflow-x-auto rounded-lg border border-emerald-500/20 bg-[#111827] p-2.5 font-mono text-[11px] text-emerald-300">
                          {comment.suggested_diff}
                        </pre>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      ) : (
        /* Review Audit History */
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-6">
          <h3 className="text-base font-bold text-white mb-4">
            Repository Code Review Audit Log
          </h3>
          <div className="space-y-3">
            {historyList.map((rec) => (
              <div
                key={rec.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#0B1020] p-4"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-white">
                      Review #{rec.id} ({rec.mode})
                    </span>
                    {getVerdictBadge(rec.verdict)}
                  </div>
                  <div className="mt-1 font-mono text-xs text-slate-400">{rec.target_summary}</div>
                  <div className="mt-1 text-[11px] text-slate-500">
                    {new Date(rec.created_at).toLocaleString()} • {rec.total_comments} comments
                  </div>
                </div>

                <div className="text-right">
                  <div className="text-lg font-black text-white">{rec.quality_score}/100</div>
                  <div className="text-[10px] text-slate-500">
                    Critical: {rec.critical_count} | High: {rec.high_count}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Automated PR Generator Modal */}
      {prModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-700 bg-[#111827] p-6 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <GitPullRequest className="h-5 w-5 text-[#6366F1]" />
                <h3 className="text-base font-bold text-white">
                  Automated Pull Request Generator
                </h3>
              </div>
              <button
                onClick={() => setPrModalOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            {/* Human Guardrail Banner */}
            <div className="my-4 flex items-center gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-xs text-amber-200">
              <Lock className="h-5 w-5 shrink-0 text-amber-400" />
              <div>
                <strong>Human-in-the-Loop Guardrail:</strong> CodePilot AI will generate a PR
                proposal and queue it in the MCP human approval queue. It will{" "}
                <strong>never</strong> automatically approve or merge into the repository.
              </div>
            </div>

            {!prResult ? (
              <div className="space-y-4">
                <div>
                  <label className="text-xs font-semibold text-slate-300">
                    Pull Request Title
                  </label>
                  <input
                    type="text"
                    value={prTitle}
                    onChange={(e) => setPrTitle(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-700 bg-[#0B1020] px-3.5 py-2 font-mono text-xs text-white focus:border-[#6366F1] focus:outline-none"
                    placeholder="fix(security): sanitize sql queries and remove mutable default"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-slate-300">
                    Modified Repository Files ({reviewResult?.reviewed_files?.length || 1})
                  </label>
                  <div className="mt-1 space-y-1 font-mono text-xs text-[#06B6D4]">
                    {(reviewResult?.reviewed_files || [filePath]).map((f: string) => (
                      <div key={f} className="rounded-lg bg-[#0B1020] px-3 py-1.5 border border-slate-800">
                        ✓ {f}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex justify-end gap-3 pt-3">
                  <button
                    onClick={() => setPrModalOpen(false)}
                    className="rounded-xl border border-slate-700 px-4 py-2 text-xs text-slate-300 hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleGeneratePRProposal}
                    disabled={generatingPR}
                    className="flex items-center gap-2 rounded-xl bg-[#6366F1] px-5 py-2 text-xs font-bold text-white shadow hover:bg-[#5558E6] disabled:opacity-50"
                  >
                    <Play className={`h-3.5 w-3.5 ${generatingPR ? "animate-spin" : ""}`} />
                    {generatingPR ? "Generating Proposal..." : "Queue for Human Approval"}
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-xs text-emerald-300">
                  ✓ Pull Request Proposal generated and queued in Human Approval Queue (Approval
                  ID: #{prResult.approval_id}).
                </div>

                <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1020] p-4 font-mono text-xs">
                  <div>
                    <span className="text-slate-500">Branch: </span>
                    <span className="text-white font-bold">{prResult.branch_name}</span>
                    <span className="text-slate-500"> → {prResult.base_branch}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">Commit: </span>
                    <span className="text-[#06B6D4]">{prResult.commit_message}</span>
                  </div>
                </div>

                <div>
                  <div className="text-xs font-semibold text-slate-300 mb-1">
                    Synthesized Unified Diff:
                  </div>
                  <pre className="max-h-48 overflow-y-auto rounded-xl border border-slate-800 bg-[#0B1020] p-3 font-mono text-[11px] text-emerald-400">
                    {prResult.unified_diff}
                  </pre>
                </div>

                <div className="flex justify-between items-center pt-2">
                  <button
                    onClick={() => setPrModalOpen(false)}
                    className="rounded-xl border border-slate-700 px-4 py-2 text-xs text-slate-300 hover:bg-slate-800"
                  >
                    Close
                  </button>
                  {onNavigateToMcpApprovals && (
                    <button
                      onClick={() => {
                        setPrModalOpen(false);
                        onNavigateToMcpApprovals();
                      }}
                      className="flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#6366F1] to-[#06B6D4] px-4 py-2 text-xs font-bold text-white shadow"
                    >
                      <span>Open Approval Queue</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
