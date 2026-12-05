"use client";

import React, { useState, useEffect, useCallback } from "react";
import {
  Bug,
  Search,
  AlertTriangle,
  CheckCircle2,
  ShieldCheck,
  FileCode,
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
} from "lucide-react";
import { api } from "@/lib/api";

interface BugDetectiveViewProps {
  repositoryId: number;
  repositoryName: string;
  onInspectFile: (filePath: string, startLine?: number, endLine?: number) => void;
  onSendToTestForge?: (filePath: string, testCode: string, testType: string) => void;
}

const PRESET_STACK_TRACES = [
  {
    label: "Python ZeroDivisionError (service.py:11)",
    trace: `Traceback (most recent call last):
  File "/var/app/backend/runner.py", line 42, in execute
    result = handler()
  File "src/service.py", line 11, in divide_elements
    avg = total / len(values)
ZeroDivisionError: division by zero`,
    exception: "ZeroDivisionError",
  },
  {
    label: "TypeScript TypeError (payment.ts:10)",
    trace: `TypeError: Cannot read properties of undefined (reading 'callGateway')
    at PaymentService.processRefund (src/payment.ts:10:18)
    at Object.handler (/app/controllers/refund.ts:45:12)
    at runMicrotasks (<anonymous>)`,
    exception: "TypeError",
  },
  {
    label: "Python IndexError in core.py",
    trace: `Traceback (most recent call last):
  File "src/click/core.py", line 1059, in main
    rv = self.invoke(ctx)
  File "src/click/core.py", line 1657, in invoke
    return _process_result(sub_ctx.command.invoke(sub_ctx))
IndexError: list index out of range`,
    exception: "IndexError",
  },
];

const PRESET_USER_DESCRIPTIONS = [
  "The append_to_cache function retains state across calls, causing dirty data in the cache list.",
  "When passing an empty container to divide_elements, it raises an unhandled ZeroDivisionError.",
  "PaymentService uses loose equality == instead of strict === causing 0 to evaluate as false.",
  "The processRefund method swallows errors in an empty catch block without logging.",
];

export default function BugDetectiveView({
  repositoryId,
  repositoryName,
  onInspectFile,
  onSendToTestForge,
}: BugDetectiveViewProps) {
  const [mode, setMode] = useState<"repo" | "files" | "function" | "stack_trace" | "user_description">("repo");
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState<any>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | "confirmed" | "possible_risk">("all");
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Form inputs
  const [targetFile, setTargetFile] = useState("src/service.py");
  const [targetSymbol, setTargetSymbol] = useState("append_to_cache");
  const [rawStackTrace, setRawStackTrace] = useState(PRESET_STACK_TRACES[0].trace);
  const [exceptionType, setExceptionType] = useState(PRESET_STACK_TRACES[0].exception);
  const [userBugDesc, setUserBugDesc] = useState(PRESET_USER_DESCRIPTIONS[0]);

  const loadSummary = useCallback(async () => {
    if (!repositoryId) return;
    setLoading(true);
    try {
      const res = await api.getBugDetectiveSummary(repositoryId);
      setData(res);
    } catch (err) {
      console.error("Failed to load bug detective summary:", err);
    } finally {
      setLoading(false);
    }
  }, [repositoryId]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  const handleRunInvestigation = async () => {
    if (!repositoryId) return;
    setLoading(true);
    try {
      const payload: any = {
        repository_id: repositoryId,
        mode,
        generate_fixes: true,
        generate_regression_tests: true,
      };

      if (mode === "files") {
        payload.file_paths = targetFile.split(",").map((s) => s.trim()).filter(Boolean);
      } else if (mode === "function") {
        payload.target_symbol = targetSymbol.trim();
        if (targetFile) payload.file_paths = [targetFile.trim()];
      } else if (mode === "stack_trace") {
        payload.stack_trace = rawStackTrace;
        payload.exception_type = exceptionType;
      } else if (mode === "user_description") {
        payload.user_description = userBugDesc;
      }

      const res = await api.investigateBug(payload);
      setData(res);
    } catch (err) {
      console.error("Bug investigation failed:", err);
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const findings = data?.findings || [];
  const filteredFindings = findings.filter((f: any) => {
    if (statusFilter !== "all" && f.status !== statusFilter) return false;
    if (severityFilter !== "all" && f.severity !== severityFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-[#111827] p-6 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#EF4444]/15 text-[#EF4444]">
              <Bug className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white">Autonomous Bug Detective</h2>
              <p className="text-xs text-slate-400">
                Root-cause analysis, stack trace correlation, verified vs. suspected defect triage, and automated regression generation.
              </p>
            </div>
          </div>
        </div>

        <button
          onClick={handleRunInvestigation}
          disabled={loading}
          className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#EF4444] to-[#F59E0B] px-5 py-2.5 text-xs font-bold text-white shadow-lg shadow-red-500/20 transition hover:opacity-90 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          <span>{loading ? "Investigating Codebase..." : "Run Investigation"}</span>
        </button>
      </div>

      {/* Mode Selector Tabs */}
      <div className="grid grid-cols-2 gap-2 rounded-xl border border-slate-800 bg-[#0B1020] p-1.5 sm:grid-cols-4">
        {[
          { id: "repo", label: "Full Repository Scan", icon: Layers },
          { id: "files", label: "Targeted Files & Fn", icon: FileCode },
          { id: "stack_trace", label: "Stack Trace Analyzer", icon: Terminal },
          { id: "user_description", label: "Bug Report Investigator", icon: Sparkles },
        ].map((item) => {
          const Icon = item.icon;
          const isActive = mode === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setMode(item.id as any)}
              className={`flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                isActive
                  ? "bg-[#6366F1] text-white shadow-md shadow-[#6366F1]/20"
                  : "text-slate-400 hover:bg-slate-800/60 hover:text-white"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>

      {/* Mode-Specific Input Panel */}
      {mode === "files" && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
          <div className="text-xs font-bold uppercase text-slate-400">Target Specific File or Function</div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="text-xs font-medium text-slate-300">File Path (relative to repo root)</label>
              <input
                type="text"
                value={targetFile}
                onChange={(e) => setTargetFile(e.target.value)}
                placeholder="src/service.py"
                className="mt-1.5 w-full rounded-xl border border-slate-700 bg-[#0B1020] px-3.5 py-2 font-mono text-xs text-white placeholder-slate-500 focus:border-[#6366F1] focus:outline-none"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-300">Target Function / Symbol (optional)</label>
              <input
                type="text"
                value={targetSymbol}
                onChange={(e) => setTargetSymbol(e.target.value)}
                placeholder="append_to_cache"
                className="mt-1.5 w-full rounded-xl border border-slate-700 bg-[#0B1020] px-3.5 py-2 font-mono text-xs text-white placeholder-slate-500 focus:border-[#6366F1] focus:outline-none"
              />
            </div>
          </div>
        </div>
      )}

      {mode === "stack_trace" && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-bold uppercase text-slate-400">Paste Runtime Exception or Stack Trace</div>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-slate-500">Presets:</span>
              {PRESET_STACK_TRACES.map((p, idx) => (
                <button
                  key={idx}
                  onClick={() => {
                    setRawStackTrace(p.trace);
                    setExceptionType(p.exception);
                  }}
                  className="rounded-lg border border-slate-700 bg-[#0B1020] px-2 py-1 text-[11px] text-slate-300 hover:border-[#6366F1] hover:text-[#6366F1]"
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          <textarea
            value={rawStackTrace}
            onChange={(e) => setRawStackTrace(e.target.value)}
            rows={5}
            placeholder="Paste raw stack trace here..."
            className="w-full rounded-xl border border-slate-700 bg-[#0B1020] p-3 font-mono text-xs text-slate-200 focus:border-[#EF4444] focus:outline-none"
          />
        </div>
      )}

      {mode === "user_description" && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-bold uppercase text-slate-400">Describe the Reported Bug / Symptom</div>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-slate-500">Quick Test:</span>
              {PRESET_USER_DESCRIPTIONS.map((d, idx) => (
                <button
                  key={idx}
                  onClick={() => setUserBugDesc(d)}
                  className="rounded-lg border border-slate-700 bg-[#0B1020] px-2 py-1 text-[11px] text-slate-300 hover:border-[#6366F1] hover:text-[#6366F1]"
                >
                  Scenario {idx + 1}
                </button>
              ))}
            </div>
          </div>

          <textarea
            value={userBugDesc}
            onChange={(e) => setUserBugDesc(e.target.value)}
            rows={3}
            placeholder="Describe what went wrong, inputs used, and observed vs expected behavior..."
            className="w-full rounded-xl border border-slate-700 bg-[#0B1020] p-3 text-xs text-slate-200 focus:border-[#6366F1] focus:outline-none"
          />
        </div>
      )}

      {/* Metrics Banner */}
      {data && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
            <div className="text-xs text-[#94A3B8]">Repository Health Score</div>
            <div className="mt-1 font-mono text-2xl font-bold text-[#22C55E]">
              {data.health_score || 88} <span className="text-xs text-slate-400">/ 100</span>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
            <div className="text-xs text-[#94A3B8]">Confirmed Bugs</div>
            <div className="mt-1 font-mono text-2xl font-bold text-[#EF4444]">
              {data.confirmed_bugs_count || 0}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
            <div className="text-xs text-[#94A3B8]">Possible Risks (Heuristic)</div>
            <div className="mt-1 font-mono text-2xl font-bold text-[#F59E0B]">
              {data.possible_risks_count || 0}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
            <div className="text-xs text-[#94A3B8]">Total Findings</div>
            <div className="mt-1 font-mono text-2xl font-bold text-white">
              {data.total_findings || findings.length}
            </div>
          </div>
        </div>
      )}

      {/* Stack Trace Correlated Frames (If Stack Trace Mode) */}
      {mode === "stack_trace" && data?.correlated_frames && (
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-3">
          <div className="flex items-center gap-2 text-xs font-bold uppercase text-slate-400">
            <Terminal className="h-4 w-4 text-[#06B6D4]" />
            <span>Execution Trace Frame Correlation ({data.correlated_frames.length} frames)</span>
          </div>
          <div className="space-y-2">
            {data.correlated_frames.map((fr: any, idx: number) => (
              <div
                key={idx}
                className={`rounded-xl border p-3 font-mono text-xs ${
                  fr.found_in_repo
                    ? "border-red-500/30 bg-red-950/10 text-red-200"
                    : "border-slate-800 bg-[#0B1020] text-slate-400"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                      Frame #{idx + 1}
                    </span>
                    <span className="font-semibold text-white">
                      {fr.repository_file || fr.raw_file}:{fr.line}
                    </span>
                    {fr.function && <span className="text-slate-400">in `{fr.function}`</span>}
                  </div>
                  {fr.found_in_repo && (
                    <button
                      onClick={() => onInspectFile(fr.repository_file, fr.line, fr.line)}
                      className="rounded bg-[#0B1020] px-2 py-0.5 text-[11px] text-[#06B6D4] hover:underline"
                    >
                      Inspect Source
                    </button>
                  )}
                </div>
                {fr.snippet && (
                  <pre className="mt-2 overflow-x-auto rounded-lg bg-black/40 p-2 text-[11px] text-slate-300">
                    {fr.snippet}
                  </pre>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Findings Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-400">Filter Status:</span>
          {(["all", "confirmed", "possible_risk"] as const).map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`rounded-lg px-2.5 py-1 text-xs font-semibold capitalize transition ${
                statusFilter === st
                  ? "bg-slate-700 text-white"
                  : "bg-slate-800/40 text-slate-400 hover:text-white"
              }`}
            >
              {st === "all" ? "All Statuses" : st === "confirmed" ? "Confirmed Only" : "Possible Risks"}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-400">Severity:</span>
          {["all", "critical", "high", "medium", "low"].map((sev) => (
            <button
              key={sev}
              onClick={() => setSeverityFilter(sev)}
              className={`rounded-lg px-2.5 py-1 text-xs font-semibold capitalize transition ${
                severityFilter === sev
                  ? "bg-slate-700 text-white"
                  : "bg-slate-800/40 text-slate-400 hover:text-white"
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      {/* Findings Cards List */}
      <div className="space-y-4">
        {filteredFindings.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-10 text-center text-sm text-slate-400">
            {loading ? "Analyzing AST syntax trees and flow..." : "No findings match the current filters."}
          </div>
        ) : (
          filteredFindings.map((f: any) => {
            const isConfirmed = f.status === "confirmed";
            return (
              <div
                key={f.id}
                className="rounded-2xl border border-slate-800 bg-[#111827] p-5 shadow-lg transition hover:border-slate-700"
              >
                {/* Header */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
                  <div className="flex flex-wrap items-center gap-2">
                    {/* Status Pill */}
                    <span
                      className={`flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                        isConfirmed
                          ? "bg-emerald-500/15 text-emerald-400 border border-emerald-500/30"
                          : "bg-amber-500/15 text-amber-400 border border-amber-500/30"
                      }`}
                    >
                      {isConfirmed ? <ShieldCheck className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
                      <span>{isConfirmed ? "Confirmed Defect" : "Possible Risk"}</span>
                    </span>

                    {/* Severity Pill */}
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                        f.severity === "critical"
                          ? "bg-rose-500/20 text-rose-400 border border-rose-500/40"
                          : f.severity === "high"
                          ? "bg-red-500/15 text-red-400"
                          : f.severity === "medium" || f.severity === "warning"
                          ? "bg-amber-500/15 text-amber-400"
                          : "bg-cyan-500/15 text-cyan-400"
                      }`}
                    >
                      {f.severity}
                    </span>

                    <span className="text-xs font-medium text-slate-400">{f.category}</span>
                    <h3 className="text-sm font-bold text-white">{f.title}</h3>
                  </div>

                  {/* File & Line Citation Button */}
                  <button
                    onClick={() => onInspectFile(f.file_path, f.start_line, f.end_line)}
                    className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#0B1020] px-3 py-1 font-mono text-xs text-[#06B6D4] transition hover:border-[#06B6D4]"
                  >
                    <FileCode className="h-3.5 w-3.5" />
                    <span>
                      {f.file_path}:{f.start_line}–{f.end_line}
                    </span>
                  </button>
                </div>

                {/* Description & Evidence */}
                <div className="my-3 space-y-2">
                  <p className="text-xs leading-relaxed text-slate-300">{f.description}</p>

                  {f.snippet && (
                    <pre className="overflow-x-auto rounded-xl border border-slate-800 bg-[#0B1020] p-3 font-mono text-xs text-slate-200">
                      {f.snippet}
                    </pre>
                  )}
                </div>

                {/* Related Tests */}
                <div className="my-2 flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-slate-400">Related Tests:</span>
                  {f.related_tests && f.related_tests.length > 0 ? (
                    f.related_tests.map((t: string) => (
                      <span
                        key={t}
                        className="rounded-lg bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-[#22C55E]"
                      >
                        ✓ {t}
                      </span>
                    ))
                  ) : (
                    <span className="rounded-lg bg-amber-950/20 px-2 py-0.5 text-[11px] text-amber-400">
                      ⚠️ No existing test coverage found (regression risk)
                    </span>
                  )}
                </div>

                {/* Suggested Fix Diff */}
                {f.suggested_fix && (
                  <div className="mt-3 rounded-xl border border-slate-800 bg-[#0B1020] p-3">
                    <div className="flex items-center justify-between pb-2 text-xs text-slate-400">
                      <span className="font-semibold text-slate-300">Suggested Unified Diff Fix:</span>
                      <button
                        onClick={() => handleCopy(`fix-${f.id}`, f.suggested_fix)}
                        className="flex items-center gap-1 text-[11px] text-[#6366F1] hover:underline"
                      >
                        {copiedId === `fix-${f.id}` ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                        <span>{copiedId === `fix-${f.id}` ? "Copied" : "Copy Patch"}</span>
                      </button>
                    </div>
                    <pre className="overflow-x-auto font-mono text-xs text-emerald-300">
                      {f.suggested_fix}
                    </pre>
                  </div>
                )}

                {/* Bottom Actions */}
                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3">
                  <div className="text-[11px] text-slate-500">
                    Confidence: <span className="font-semibold text-slate-400 capitalize">{f.confidence}</span>
                  </div>

                  <div className="flex items-center gap-2">
                    {f.regression_test && (
                      <button
                        onClick={() => handleCopy(`reg-${f.id}`, f.regression_test)}
                        className="flex items-center gap-1 rounded-lg border border-slate-700 bg-[#0B1020] px-3 py-1.5 text-xs font-semibold text-slate-300 hover:text-white"
                      >
                        {copiedId === `reg-${f.id}` ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                        <span>Copy Regression Test</span>
                      </button>
                    )}

                    {onSendToTestForge && f.regression_test && (
                      <button
                        onClick={() => onSendToTestForge(f.file_path, f.regression_test, "regression")}
                        className="flex items-center gap-1.5 rounded-lg bg-[#6366F1] px-3.5 py-1.5 text-xs font-semibold text-white shadow-md shadow-[#6366F1]/25 hover:bg-[#5558E6]"
                      >
                        <Play className="h-3.5 w-3.5" />
                        <span>Run in TestForge AI</span>
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
