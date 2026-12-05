"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  ShieldAlert,
  ShieldCheck,
  RefreshCw,
  FileCode,
  Search,
  Lock,
  History,
  AlertTriangle,
} from "lucide-react";
import { api } from "@/lib/api";

interface SecurityAuditorViewProps {
  repositoryId: number;
  repositoryName: string;
  onInspectFile: (filePath: string, startLine?: number, endLine?: number) => void;
}

const SEV_STYLES: Record<string, string> = {
  critical: "border-[#EF4444]/40 bg-[#EF4444]/10 text-[#EF4444]",
  high: "border-[#F97316]/40 bg-[#F97316]/10 text-[#F97316]",
  medium: "border-[#F59E0B]/40 bg-[#F59E0B]/10 text-[#F59E0B]",
  low: "border-[#06B6D4]/40 bg-[#06B6D4]/10 text-[#06B6D4]",
};

export default function SecurityAuditorView({
  repositoryId,
  repositoryName,
  onInspectFile,
}: SecurityAuditorViewProps) {
  const [audit, setAudit] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState("");
  const [sevFilter, setSevFilter] = useState<string>("all");
  const [catFilter, setCatFilter] = useState<string>("all");
  const [query, setQuery] = useState("");

  const loadExisting = useCallback(async () => {
    if (!repositoryId) return;
    try {
      const [latestRes, histRes] = await Promise.all([
        api.getLatestSecurityAudit(repositoryId),
        api.getSecurityAuditHistory(repositoryId, 10),
      ]);
      setAudit(latestRes.record || null);
      setHistory(histRes.history || []);
    } catch (err) {
      console.error("Failed loading security audit:", err);
    }
  }, [repositoryId]);

  useEffect(() => {
    loadExisting();
  }, [loadExisting]);

  const handleScan = async () => {
    if (!repositoryId) return;
    setScanning(true);
    setError("");
    try {
      const rec = await api.runSecurityScan(repositoryId);
      setAudit(rec);
      const histRes = await api.getSecurityAuditHistory(repositoryId, 10);
      setHistory(histRes.history || []);
    } catch (err: any) {
      setError(err.message || "Security scan failed.");
    } finally {
      setScanning(false);
    }
  };

  const findings = (audit?.findings || []).filter((f: any) => {
    if (sevFilter !== "all" && f.severity !== sevFilter) return false;
    if (catFilter !== "all" && f.category !== catFilter) return false;
    if (
      query.trim() &&
      !`${f.file_path} ${f.category} ${f.explanation} ${f.cwe}`.toLowerCase().includes(query.toLowerCase())
    ) {
      return false;
    }
    return true;
  });

  const categories = Object.keys(audit?.category_breakdown || {});

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-[#111827] p-5">
        <div>
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-5 w-5 text-[#EF4444]" />
            <h2 className="text-lg font-bold text-white">AI Security Auditor</h2>
            <span className="rounded-full bg-[#6366F1]/15 px-2.5 py-0.5 font-mono text-xs text-[#6366F1]">
              {repositoryName}
            </span>
          </div>
          <p className="mt-1 text-xs text-[#94A3B8]">
            Deterministic 12-category vulnerability scanner (secrets, auth, SQLi, XSS, deserialization, path traversal, command injection, crypto, config, CVEs). Detected secrets are strictly redacted; source files are never modified automatically.
          </p>
        </div>

        <button
          onClick={handleScan}
          disabled={scanning}
          className="flex items-center gap-2 rounded-xl bg-[#EF4444] px-5 py-2.5 text-xs font-bold text-white shadow-lg shadow-[#EF4444]/20 hover:bg-[#DC2626] disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${scanning ? "animate-spin" : ""}`} />
          {scanning ? "Scanning Repository..." : "Run Security Audit"}
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 p-3 text-xs text-[#EF4444]">
          {error}
        </div>
      )}

      {!audit ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-700 bg-[#111827]/60 p-12 text-center">
          <Lock className="h-10 w-10 text-slate-500" />
          <h3 className="mt-3 text-sm font-bold text-white">No Security Audit Run Yet</h3>
          <p className="mt-1 max-w-md text-xs text-slate-400">
            Click &ldquo;Run Security Audit&rdquo; to deterministically inspect source code, configuration files, and package dependencies across 12 vulnerability classes.
          </p>
        </div>
      ) : (
        <>
          {/* Severity Cards */}
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
              <div className="text-[11px] text-[#94A3B8]">Security Score</div>
              <div
                className={`mt-1 font-mono text-2xl font-bold ${
                  audit.security_score >= 80
                    ? "text-[#22C55E]"
                    : audit.security_score >= 55
                    ? "text-[#F59E0B]"
                    : "text-[#EF4444]"
                }`}
              >
                {audit.security_score}/100
              </div>
              <div className="mt-0.5 text-[10px] uppercase text-slate-400">
                Risk: {audit.risk_level}
              </div>
            </div>
            <div className="rounded-2xl border border-[#EF4444]/30 bg-[#111827] p-4">
              <div className="text-[11px] text-[#EF4444]">Critical</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#EF4444]">
                {audit.critical_count}
              </div>
            </div>
            <div className="rounded-2xl border border-[#F97316]/30 bg-[#111827] p-4">
              <div className="text-[11px] text-[#F97316]">High</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#F97316]">
                {audit.high_count}
              </div>
            </div>
            <div className="rounded-2xl border border-[#F59E0B]/30 bg-[#111827] p-4">
              <div className="text-[11px] text-[#F59E0B]">Medium</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#F59E0B]">
                {audit.medium_count}
              </div>
            </div>
            <div className="rounded-2xl border border-[#06B6D4]/30 bg-[#111827] p-4">
              <div className="text-[11px] text-[#06B6D4]">Low</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#06B6D4]">
                {audit.low_count}
              </div>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
              <div className="text-[11px] text-[#94A3B8]">Files Scanned</div>
              <div className="mt-1 font-mono text-2xl font-bold text-white">
                {audit.files_scanned}
              </div>
            </div>
          </div>

          <div className="cp-panel space-y-2.5 p-4 text-xs text-[var(--cp-text-secondary)]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>{audit.summary}</span>
              <span className="font-mono text-[10px] uppercase text-[var(--cp-text-muted)]">
                SEVERITY DISTRIBUTION ({audit.total_findings} TOTAL)
              </span>
            </div>
            {audit.total_findings > 0 && (
              <div className="flex h-2 w-full overflow-hidden rounded-[2px] bg-[var(--cp-bg)]">
                {audit.critical_count > 0 && (
                  <div
                    style={{ width: `${(audit.critical_count / audit.total_findings) * 100}%` }}
                    className="bg-[#E86B6B]"
                    title={`Critical: ${audit.critical_count}`}
                  />
                )}
                {audit.high_count > 0 && (
                  <div
                    style={{ width: `${(audit.high_count / audit.total_findings) * 100}%` }}
                    className="bg-[#E8A85B]"
                    title={`High: ${audit.high_count}`}
                  />
                )}
                {audit.medium_count > 0 && (
                  <div
                    style={{ width: `${(audit.medium_count / audit.total_findings) * 100}%` }}
                    className="bg-[#55D9C5]"
                    title={`Medium: ${audit.medium_count}`}
                  />
                )}
                {audit.low_count > 0 && (
                  <div
                    style={{ width: `${(audit.low_count / audit.total_findings) * 100}%` }}
                    className="bg-[#849B83]"
                    title={`Low: ${audit.low_count}`}
                  />
                )}
              </div>
            )}
          </div>

          {/* Filter Bar */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter findings by file, CWE, or category..."
                className="w-full rounded-xl border border-slate-800 bg-[#111827] py-2 pl-9 pr-3 text-xs text-white focus:border-[#6366F1] focus:outline-none"
              />
            </div>

            <select
              value={sevFilter}
              onChange={(e) => setSevFilter(e.target.value)}
              className="rounded-xl border border-slate-800 bg-[#111827] px-3 py-2 text-xs text-white"
            >
              <option value="all">All Severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>

            <select
              value={catFilter}
              onChange={(e) => setCatFilter(e.target.value)}
              className="rounded-xl border border-slate-800 bg-[#111827] px-3 py-2 text-xs text-white"
            >
              <option value="all">All Categories ({categories.length})</option>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c} ({audit.category_breakdown[c]})
                </option>
              ))}
            </select>
          </div>

          {/* Findings List */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="space-y-3 lg:col-span-2">
              {findings.length === 0 ? (
                <div className="flex items-center gap-3 rounded-2xl border border-[#22C55E]/30 bg-[#22C55E]/10 p-5 text-xs text-[#22C55E]">
                  <ShieldCheck className="h-5 w-5" />
                  <span>No security findings match the active filter criteria.</span>
                </div>
              ) : (
                findings.map((f: any, idx: number) => (
                  <div
                    key={f.id || idx}
                    className="rounded-2xl border border-slate-800 bg-[#111827] p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                            SEV_STYLES[f.severity] || SEV_STYLES.low
                          }`}
                        >
                          {f.severity}
                        </span>
                        <span className="text-xs font-bold text-white">{f.category}</span>
                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                          {f.cwe} • {f.rule_id}
                        </span>
                      </div>

                      <button
                        onClick={() => onInspectFile(f.file_path, f.line_number, f.end_line + 15)}
                        className="flex items-center gap-1 rounded-lg border border-slate-700 bg-[#0B1020] px-2.5 py-1 font-mono text-[11px] text-[#06B6D4] hover:border-[#06B6D4]"
                      >
                        <FileCode className="h-3 w-3" />
                        {f.file_path}:{f.line_number}
                      </button>
                    </div>

                    <p className="text-xs text-slate-200">{f.explanation}</p>

                    <div className="rounded-lg border border-slate-800 bg-[#0B1020] px-3 py-2 font-mono text-[11px] text-amber-300 overflow-x-auto">
                      {f.evidence}
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 text-[11px]">
                      <div className="rounded-lg bg-slate-900/80 p-2.5">
                        <span className="font-semibold text-[#EF4444]">Impact: </span>
                        <span className="text-slate-300">{f.impact}</span>
                      </div>
                      <div className="rounded-lg bg-slate-900/80 p-2.5">
                        <span className="font-semibold text-[#22C55E]">Recommended Fix: </span>
                        <span className="text-slate-300">{f.recommended_fix}</span>
                      </div>
                    </div>

                    <div className="text-[10px] text-slate-400">
                      Confidence: <strong className="uppercase text-slate-200">{f.confidence}</strong>
                    </div>
                  </div>
                ))
              )}
            </div>

            {/* Audit History Sidebar */}
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 h-fit">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-300">
                <History className="h-4 w-4 text-[#06B6D4]" />
                Scan History ({history.length})
              </div>
              <div className="mt-3 space-y-2">
                {history.map((h) => (
                  <button
                    key={h.id}
                    onClick={() => setAudit(h)}
                    className={`w-full rounded-xl border p-3 text-left text-xs transition ${
                      audit?.id === h.id
                        ? "border-[#6366F1] bg-[#6366F1]/10"
                        : "border-slate-800 bg-[#0B1020] hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold text-white">Score: {h.security_score}</span>
                      <span className="text-[10px] uppercase text-slate-400">{h.risk_level}</span>
                    </div>
                    <div className="mt-1 text-[11px] text-slate-400">
                      {h.critical_count}C / {h.high_count}H / {h.medium_count}M / {h.low_count}L
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-500">
                      {h.created_at ? new Date(h.created_at).toLocaleString() : ""}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
