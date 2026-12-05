"use client";

import React, { useState, useEffect, useCallback } from "react";
import {
  FlaskConical,
  Play,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  FileCode,
  RefreshCw,
  Clock,
  Terminal,
  Sparkles,
  Layers,
  GitBranch,
  Activity,
  Edit3,
  Sliders,
  Filter,
  ShieldAlert,
  ArrowRight,
  Copy,
  Check,
} from "lucide-react";
import { api } from "@/lib/api";

interface TestForgeViewProps {
  repositoryId: number;
  repositoryName: string;
  initialSubMode?: string;
  onInspectFile: (filePath: string, startLine?: number, endLine?: number) => void;
}

export type TestSuiteType =
  | "unit"
  | "integration"
  | "api"
  | "edge_case"
  | "negative"
  | "regression"
  | "boundary";

export default function TestForgeView({
  repositoryId,
  repositoryName,
  initialSubMode = "coverage",
  onInspectFile,
}: TestForgeViewProps) {
  const [activeTab, setActiveTab] = useState<
    "coverage" | "studio" | "results" | "regression" | "auditor"
  >(
    initialSubMode === "testforge" || initialSubMode === "studio"
      ? "studio"
      : initialSubMode === "auditor" || initialSubMode === "bugs"
      ? "auditor"
      : "coverage"
  );

  // Targets & Studio State
  const [targets, setTargets] = useState<any[]>([]);
  const [selectedFile, setSelectedFile] = useState<string>("");
  const [selectedSymbol, setSelectedSymbol] = useState<string>("");
  const [testType, setTestType] = useState<TestSuiteType>("unit");
  const [simulateFailure, setSimulateFailure] = useState(false);
  const [customInstructions, setCustomInstructions] = useState("");
  const [generating, setGenerating] = useState(false);
  const [generatedSuite, setGeneratedSuite] = useState<any>(null);
  const [editableCode, setEditableCode] = useState<string>("");

  // Execution & Diagnostics State
  const [executing, setExecuting] = useState(false);
  const [executionResult, setExecutionResult] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);

  // Coverage Intelligence State
  const [coverageData, setCoverageData] = useState<any>(null);
  const [loadingCoverage, setLoadingCoverage] = useState(false);
  const [coverageFilter, setCoverageFilter] = useState<string>("all");

  // Regression Impact State
  const [modifiedFilesInput, setModifiedFilesInput] = useState<string>("");
  const [regressionData, setRegressionData] = useState<any>(null);
  const [loadingRegression, setLoadingRegression] = useState(false);

  // Test Quality Auditor State
  const [auditData, setAuditData] = useState<any>(null);
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [auditFilter, setAuditFilter] = useState<string>("all");

  // UI helpers
  const [copiedDiff, setCopiedDiff] = useState(false);

  const loadCoverage = useCallback(() => {
    if (!repositoryId) return;
    setLoadingCoverage(true);
    api
      .getTestCoverage(repositoryId)
      .then((res) => setCoverageData(res))
      .catch((err) => console.error("Failed loading test coverage:", err))
      .finally(() => setLoadingCoverage(false));
  }, [repositoryId]);

  // Load initial targets and history
  useEffect(() => {
    if (!repositoryId) return;

    api
      .getTestTargets(repositoryId)
      .then((res) => {
        const list = res.targets || [];
        setTargets(list);
        if (list.length > 0) {
          setSelectedFile((prev) => {
            if (prev) return prev;
            const firstSym = list[0].testable_symbols?.[0]?.name || "";
            setSelectedSymbol(firstSym);
            setModifiedFilesInput(list[0].file_path);
            return list[0].file_path;
          });
        }
      })
      .catch((err) => console.error("Failed loading test targets:", err));

    api
      .getTestHistory(repositoryId)
      .then((res) => {
        setHistory(res.executions || []);
        if (res.executions && res.executions.length > 0) {
          setExecutionResult((prev: any) => prev ?? res.executions[0]);
        }
      })
      .catch((err) => console.error("Failed loading test history:", err));

    loadCoverage();
  }, [repositoryId, loadCoverage]);

  const loadRegressionImpact = () => {
    if (!repositoryId) return;
    const fileList = modifiedFilesInput
      .split(/[\n,]/)
      .map((f) => f.trim())
      .filter(Boolean);

    if (fileList.length === 0) return;

    setLoadingRegression(true);
    api
      .getRegressionImpact({
        repository_id: repositoryId,
        modified_files: fileList,
      })
      .then((res) => setRegressionData(res))
      .catch((err) => console.error("Failed analyzing regression impact:", err))
      .finally(() => setLoadingRegression(false));
  };

  const loadTestAudit = () => {
    if (!repositoryId) return;
    setLoadingAudit(true);
    api
      .auditRepositoryTests(repositoryId)
      .then((res) => setAuditData(res))
      .catch((err) => console.error("Failed auditing tests:", err))
      .finally(() => setLoadingAudit(false));
  };

  // Helper when clicking "Generate Test" from Coverage or Regression
  const navigateToStudioWithTarget = (
    filePath: string,
    symbolName = "",
    recommendedType: TestSuiteType = "unit"
  ) => {
    setSelectedFile(filePath);
    setSelectedSymbol(symbolName);
    setTestType(recommendedType);
    setActiveTab("studio");
  };

  const [approvalError, setApprovalError] = useState<string | null>(null);

  // Current target object in studio
  const currentTargetObj = targets.find((t) => t.file_path === selectedFile);
  const availableSymbols = currentTargetObj?.testable_symbols || [];

  const handleGenerateSuite = async () => {
    if (!repositoryId || !selectedFile) return;
    setGenerating(true);
    setApprovalError(null);
    try {
      const suite = await api.generateTests({
        repository_id: repositoryId,
        file_path: selectedFile,
        target_symbol: selectedSymbol,
        test_type: testType,
        include_failure_simulation: simulateFailure,
        custom_instructions: customInstructions || undefined,
      });
      setGeneratedSuite(suite);
      setEditableCode(suite.generated_test_code || "");
    } catch (err: any) {
      console.error("Failed generating test suite:", err);
      setApprovalError(err?.message || "Failed generating test suite.");
    } finally {
      setGenerating(false);
    }
  };

  const handleReject = async () => {
    if (!generatedSuite) return;
    if (generatedSuite.approval_token) {
      try {
        await api.rejectTest({
          approval_token: generatedSuite.approval_token,
          reviewer_note: "Rejected by developer in review gate",
        });
      } catch (err) {
        console.error("Failed recording test rejection:", err);
      }
    }
    setGeneratedSuite(null);
    setEditableCode("");
    setApprovalError(null);
  };

  const handleApproveAndExecute = async () => {
    if (!generatedSuite || !repositoryId) return;
    setExecuting(true);
    setApprovalError(null);
    try {
      if (generatedSuite.approval_token) {
        await api.approveTest({
          approval_token: generatedSuite.approval_token,
          test_code: editableCode,
          reviewer_note: "Approved by developer via TestForge Review Gate",
        });
      }
      const res = await api.executeTests({
        repository_id: repositoryId,
        file_path: generatedSuite.target_file_path,
        target_symbol: generatedSuite.target_symbol,
        test_type: generatedSuite.test_type,
        generated_test_code: editableCode,
        edge_cases_covered: generatedSuite.edge_cases_covered || [],
        developer_approved: true,
        approval_token: generatedSuite.approval_token,
      });
      setExecutionResult(res);
      setActiveTab("results");
      const hist = await api.getTestHistory(repositoryId);
      setHistory(hist.executions || []);
      loadCoverage(); // Refresh coverage metrics
    } catch (err: any) {
      console.error("Isolated test execution failed:", err);
      setApprovalError(err?.message || "Execution failed or blocked by security gate.");
    } finally {
      setExecuting(false);
    }
  };

  const copySuggestedFix = (diff: string) => {
    navigator.clipboard.writeText(diff);
    setCopiedDiff(true);
    setTimeout(() => setCopiedDiff(false), 2000);
  };

  // Filtered findings for Coverage Intelligence
  const filteredCoverageFindings = (coverageData?.findings || []).filter(
    (f: any) => coverageFilter === "all" || f.risk_level === coverageFilter
  );

  return (
    <div className="space-y-6">
      {/* TestForge AI 2.0 Header & Sub-Tab Switcher */}
      <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#06B6D4]/15 text-[#06B6D4] ring-1 ring-[#06B6D4]/30">
              <FlaskConical className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-bold text-white">
                  TESTFORGE AI 2.0: Test Intelligence & Isolated Runner
                </h2>
                <span className="rounded-md bg-[#06B6D4]/10 px-2 py-0.5 text-[11px] font-semibold text-[#06B6D4]">
                  Polyglot AST Grounded
                </span>
              </div>
              <p className="text-xs text-[#94A3B8]">
                Intelligent test coverage analysis • 7 test suite types • Human-in-the-Loop review gate • 8-way diagnostic engine • Call-graph regression tracing
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-1 rounded-xl border border-slate-800 bg-[#0B1020] p-1 text-xs">
            <button
              onClick={() => setActiveTab("coverage")}
              className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 font-semibold transition ${
                activeTab === "coverage"
                  ? "bg-[#06B6D4] text-slate-950 shadow-md"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Activity className="h-3.5 w-3.5" />
              Coverage Intelligence
            </button>
            <button
              onClick={() => setActiveTab("studio")}
              className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 font-semibold transition ${
                activeTab === "studio"
                  ? "bg-[#6366F1] text-white shadow-md"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Test Studio & Review Gate
              {generatedSuite && (
                <span className="ml-1 inline-block h-2 w-2 rounded-full bg-[#22C55E]" />
              )}
            </button>
            <button
              onClick={() => setActiveTab("results")}
              className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 font-semibold transition ${
                activeTab === "results"
                  ? "bg-[#22C55E] text-slate-950 shadow-md"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Play className="h-3.5 w-3.5" />
              Execution & Diagnostics
              {history.length > 0 && ` (${history.length})`}
            </button>
            <button
              onClick={() => {
                setActiveTab("regression");
                if (!regressionData) loadRegressionImpact();
              }}
              className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 font-semibold transition ${
                activeTab === "regression"
                  ? "bg-[#F59E0B] text-slate-950 shadow-md"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <GitBranch className="h-3.5 w-3.5" />
              Regression Impact Hub
            </button>
            <button
              onClick={() => {
                setActiveTab("auditor");
                if (!auditData) loadTestAudit();
              }}
              className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 font-semibold transition ${
                activeTab === "auditor"
                  ? "bg-[#EC4899] text-white shadow-md"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              Test Quality Auditor
            </button>
          </div>
        </div>
      </div>

      {/* =========================================================================
          SUB-TAB 1: COVERAGE INTELLIGENCE
          ========================================================================= */}
      {activeTab === "coverage" && (
        <div className="space-y-6">
          {/* Top KPI Cards */}
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
              <div className="text-xs text-[#94A3B8]">Discovered Symbols</div>
              <div className="mt-1 font-mono text-2xl font-bold text-white">
                {coverageData?.total_discovered_symbols ?? "..."}
              </div>
              <div className="mt-1 text-[11px] text-slate-500">Across 10 AST languages</div>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
              <div className="text-xs text-[#94A3B8]">Covered in Tests</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#22C55E]">
                {coverageData?.covered_symbols_count ?? "..."}
              </div>
              <div className="mt-1 text-[11px] text-slate-500">
                {coverageData?.test_files_detected ?? 0} test files detected
              </div>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
              <div className="text-xs text-[#94A3B8]">Untested Symbols</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#EF4444]">
                {coverageData?.untested_symbols_count ?? "..."}
              </div>
              <div className="mt-1 text-[11px] text-slate-500">Missing test coverage</div>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
              <div className="text-xs text-[#94A3B8]">Estimated Symbol Coverage</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#06B6D4]">
                {coverageData?.estimated_symbol_coverage !== undefined
                  ? `${coverageData.estimated_symbol_coverage}%`
                  : "..."}
              </div>
              <div className="mt-1 text-[10px] text-slate-500">AST symbol coverage model</div>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
              <div className="text-xs text-[#94A3B8]">Risk Breakdown</div>
              <div className="mt-1.5 flex items-center gap-1.5 font-mono text-xs font-bold">
                <span className="rounded bg-red-950/80 px-1.5 py-0.5 text-red-400" title="Critical">
                  C:{coverageData?.risk_summary?.critical ?? 0}
                </span>
                <span className="rounded bg-amber-950/80 px-1.5 py-0.5 text-amber-400" title="High">
                  H:{coverageData?.risk_summary?.high ?? 0}
                </span>
                <span className="rounded bg-blue-950/80 px-1.5 py-0.5 text-blue-400" title="Medium">
                  M:{coverageData?.risk_summary?.medium ?? 0}
                </span>
              </div>
              <div className="mt-1 text-[10px] text-slate-500">Prioritized risk tiers</div>
            </div>
          </div>

          {/* Controls & Filter Bar */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-[#111827] p-4">
            <div className="flex items-center gap-2">
              <Filter className="h-4 w-4 text-slate-400" />
              <span className="text-xs font-semibold text-slate-300">Filter Risk Tier:</span>
              {(["all", "critical", "high", "medium", "low"] as const).map((lvl) => (
                <button
                  key={lvl}
                  onClick={() => setCoverageFilter(lvl)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold uppercase transition ${
                    coverageFilter === lvl
                      ? "bg-[#06B6D4] text-slate-950 font-bold"
                      : "bg-[#0B1020] text-slate-400 hover:text-white"
                  }`}
                >
                  {lvl}
                </button>
              ))}
            </div>

            <button
              onClick={loadCoverage}
              disabled={loadingCoverage}
              className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#0B1020] px-3 py-1.5 text-xs text-slate-300 hover:border-slate-500"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingCoverage ? "animate-spin" : ""}`} />
              Rescan Coverage
            </button>
          </div>

          {/* Discovered Test Files Banner */}
          {coverageData?.test_files && coverageData.test_files.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-[#0B1020] p-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-400">
                <FileCode className="h-4 w-4 text-[#06B6D4]" />
                <span>Detected Existing Test Suites ({coverageData.test_files.length})</span>
              </div>
              <div className="mt-2.5 flex flex-wrap gap-2">
                {coverageData.test_files.map((tf: any, i: number) => (
                  <span
                    key={i}
                    onClick={() => onInspectFile(tf.file_path, 1, tf.line_count)}
                    className="cursor-pointer rounded-md border border-slate-800 bg-[#111827] px-2.5 py-1 font-mono text-[11px] text-slate-300 transition hover:border-[#06B6D4] hover:text-[#06B6D4]"
                  >
                    {tf.file_path} ({tf.line_count}L • {tf.language})
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Missing Coverage Findings Table */}
          <div className="space-y-3">
            <h3 className="text-sm font-bold text-white">
              Prioritized Untested Production Symbols ({filteredCoverageFindings.length})
            </h3>

            {loadingCoverage ? (
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-12 text-center text-sm text-slate-400">
                <RefreshCw className="mx-auto mb-2 h-6 w-6 animate-spin text-[#06B6D4]" />
                Cross-referencing AST production symbols with existing test suites...
              </div>
            ) : filteredCoverageFindings.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-8 text-center text-xs text-slate-400">
                No untested symbols found for the selected filter tier.
              </div>
            ) : (
              <div className="space-y-3">
                {filteredCoverageFindings.map((finding: any, idx: number) => {
                  const riskBadgeClass =
                    finding.risk_level === "critical"
                      ? "bg-red-500/15 text-red-400 border-red-500/30"
                      : finding.risk_level === "high"
                      ? "bg-amber-500/15 text-amber-400 border-amber-500/30"
                      : finding.risk_level === "medium"
                      ? "bg-blue-500/15 text-blue-400 border-blue-500/30"
                      : "bg-slate-700/30 text-slate-400 border-slate-700";

                  const recommendedType: TestSuiteType = finding.is_critical_logic
                    ? "negative"
                    : finding.is_api_route
                    ? "api"
                    : "unit";

                  return (
                    <div
                      key={idx}
                      className="rounded-2xl border border-slate-800 bg-[#111827] p-4 transition hover:border-slate-700"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5">
                          <span
                            className={`rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase ${riskBadgeClass}`}
                          >
                            {finding.risk_level}
                          </span>
                          <span className="font-mono text-sm font-bold text-white">
                            {finding.symbol_name}
                          </span>
                          <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-400">
                            {finding.symbol_type}
                          </span>
                          {finding.is_critical_logic && (
                            <span className="rounded bg-red-950/60 px-2 py-0.5 text-[10px] text-red-300">
                              Security / Critical Logic
                            </span>
                          )}
                          {finding.is_api_route && (
                            <span className="rounded bg-indigo-950/60 px-2 py-0.5 text-[10px] text-indigo-300">
                              API Endpoint
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          <button
                            onClick={() =>
                              onInspectFile(
                                finding.file_path,
                                finding.start_line,
                                finding.end_line
                              )
                            }
                            className="rounded-lg border border-slate-700 bg-[#0B1020] px-2.5 py-1 font-mono text-[11px] text-[#06B6D4] hover:border-[#06B6D4]"
                          >
                            {finding.file_path}:L{finding.start_line}
                          </button>
                          <button
                            onClick={() =>
                              navigateToStudioWithTarget(
                                finding.file_path,
                                finding.symbol_name,
                                recommendedType
                              )
                            }
                            className="flex items-center gap-1 rounded-lg bg-[#6366F1] px-3 py-1 text-xs font-semibold text-white shadow hover:bg-[#5558E6]"
                          >
                            <Sparkles className="h-3.5 w-3.5" />
                            Generate Test in Studio →
                          </button>
                        </div>
                      </div>

                      <p className="mt-2 text-xs leading-relaxed text-[#94A3B8]">
                        {finding.reason}
                      </p>

                      {finding.recommended_scenarios && (
                        <div className="mt-2.5 rounded-xl border border-slate-800 bg-[#0B1020] p-2.5">
                          <div className="text-[11px] font-semibold text-slate-300">
                            Recommended Test Scenarios:
                          </div>
                          <ul className="mt-1 space-y-1 text-[11px] text-slate-400">
                            {finding.recommended_scenarios.map((sc: string, sIdx: number) => (
                              <li key={sIdx} className="flex items-start gap-1.5">
                                <span className="text-[#06B6D4]">•</span>
                                <span>{sc}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {/* =========================================================================
          SUB-TAB 2: TEST STUDIO & HUMAN REVIEW GATE
          ========================================================================= */}
      {activeTab === "studio" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Column: Test Parameters */}
          <div className="space-y-6 lg:col-span-5">
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="text-sm font-bold text-white">
                1. Select Target & Test Strategy
              </h3>

              <div className="mt-4 space-y-4">
                <div>
                  <label className="block text-xs font-medium text-[#94A3B8]">
                    Source File ({targets.length} available)
                  </label>
                  <select
                    value={selectedFile}
                    onChange={(e) => {
                      const fp = e.target.value;
                      setSelectedFile(fp);
                      const tObj = targets.find((t) => t.file_path === fp);
                      setSelectedSymbol(tObj?.testable_symbols?.[0]?.name || "");
                    }}
                    className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2.5 font-mono text-xs text-white focus:border-[#06B6D4] focus:outline-none"
                  >
                    {targets.map((t) => (
                      <option key={t.file_path} value={t.file_path}>
                        {t.file_path} ({t.language})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#94A3B8]">
                    Target Function / Method / Class
                  </label>
                  <select
                    value={selectedSymbol}
                    onChange={(e) => setSelectedSymbol(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2.5 font-mono text-xs text-white focus:border-[#06B6D4] focus:outline-none"
                  >
                    <option value="">(Entire File / Module Level)</option>
                    {availableSymbols.map((s: any, idx: number) => (
                      <option key={idx} value={s.name}>
                        {s.name} ({s.symbol_type} • L{s.start_line}–L{s.end_line})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#94A3B8]">
                    Test Suite Type (7 Archetypes)
                  </label>
                  <div className="mt-1.5 grid grid-cols-2 gap-1.5 sm:grid-cols-4">
                    {(
                      [
                        "unit",
                        "integration",
                        "api",
                        "edge_case",
                        "negative",
                        "regression",
                        "boundary",
                      ] as TestSuiteType[]
                    ).map((tt) => (
                      <button
                        key={tt}
                        type="button"
                        onClick={() => setTestType(tt)}
                        className={`rounded-lg border py-2 text-[11px] font-semibold uppercase transition ${
                          testType === tt
                            ? "border-[#06B6D4] bg-[#06B6D4]/15 text-[#06B6D4] shadow-sm"
                            : "border-slate-800 bg-[#0B1020] text-slate-400 hover:text-white"
                        }`}
                      >
                        {tt.replace("_", " ")}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#94A3B8]">
                    Custom Test Instructions (Optional)
                  </label>
                  <input
                    type="text"
                    value={customInstructions}
                    onChange={(e) => setCustomInstructions(e.target.value)}
                    placeholder="e.g., Assert specific HTTP status codes or mock external API dependencies"
                    className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2 text-xs text-white focus:border-[#06B6D4] focus:outline-none placeholder:text-slate-600"
                  />
                </div>

                <label className="flex cursor-pointer items-center gap-2 pt-1 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={simulateFailure}
                    onChange={(e) => setSimulateFailure(e.target.checked)}
                    className="rounded border-slate-700 bg-[#0B1020]"
                  />
                  <span>
                    Include failing edge case (to test 8-way Failure Diagnostician & Fix Diff)
                  </span>
                </label>

                <button
                  onClick={handleGenerateSuite}
                  disabled={generating || !selectedFile}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#6366F1] py-3 text-xs font-bold text-white shadow-lg shadow-[#6366F1]/20 hover:bg-[#5558E6] disabled:opacity-50"
                >
                  {generating ? (
                    <>
                      <RefreshCw className="h-4 w-4 animate-spin" />
                      Synthesizing Context-Aware Test Suite...
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-4 w-4" />
                      Generate Test Suite & Invariants
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Invariants & Edge Cases Summary */}
            {generatedSuite?.edge_cases_covered && (
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <div className="flex items-center gap-2 text-xs font-bold text-white">
                  <CheckCircle2 className="h-4 w-4 text-[#22C55E]" />
                  <span>Synthesized Invariants & Edge Cases:</span>
                </div>
                <div className="mt-3 space-y-2">
                  {generatedSuite.edge_cases_covered.map((ec: string, i: number) => (
                    <div key={i} className="flex items-start gap-2 text-xs text-[#94A3B8]">
                      <span className="text-[#22C55E]">•</span>
                      <span>{ec}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Right Column: Strict Human-in-the-Loop Review Gate */}
          <div className="space-y-6 lg:col-span-7">
            {generatedSuite ? (
              <div className="space-y-4 rounded-2xl border border-[#06B6D4]/40 bg-[#111827] p-5 shadow-2xl">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="h-5 w-5 text-[#06B6D4]" />
                    <span className="text-sm font-bold text-white">
                      Human Review Gate (Step 2: Inspect, Edit & Approve)
                    </span>
                  </div>
                  <div className="flex items-center gap-2 font-mono text-xs text-slate-400">
                    <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-[#06B6D4]">
                      {generatedSuite.framework}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-slate-300">
                      {generatedSuite.test_type}
                    </span>
                  </div>
                </div>

                <div className="text-xs text-[#94A3B8]">
                  CodePilot AI generated this test suite. You can inspect or modify the code directly before approving execution in the isolated sandbox.
                </div>

                <div className="relative">
                  <textarea
                    value={editableCode}
                    onChange={(e) => setEditableCode(e.target.value)}
                    rows={18}
                    className="w-full rounded-xl border border-slate-800 bg-[#0B1020] p-4 font-mono text-xs leading-relaxed text-slate-200 focus:border-[#06B6D4] focus:outline-none"
                    spellCheck={false}
                  />
                  <span className="absolute bottom-3 right-3 text-[10px] text-slate-500">
                    Editable by Developer • Human-in-the-Loop
                  </span>
                </div>

                {approvalError && (
                  <div className="rounded-xl border border-red-500/40 bg-red-950/30 p-3 text-xs text-red-300">
                    <span className="font-bold">Security / Review Gate Alert: </span>
                    {approvalError}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                  <button
                    onClick={handleReject}
                    className="rounded-xl border border-slate-700 bg-[#0B1020] px-4 py-2.5 text-xs font-semibold text-slate-400 hover:border-red-500 hover:text-red-400"
                  >
                    Reject & Clear
                  </button>

                  <button
                    onClick={handleApproveAndExecute}
                    disabled={executing || !editableCode.trim()}
                    className="flex items-center gap-2 rounded-xl bg-[#22C55E] px-6 py-3 text-xs font-bold text-slate-950 shadow-lg shadow-[#22C55E]/20 hover:opacity-95 disabled:opacity-50"
                  >
                    {executing ? (
                      <>
                        <RefreshCw className="h-4 w-4 animate-spin" />
                        Executing in Isolated Sandbox...
                      </>
                    ) : (
                      <>
                        <Play className="h-4 w-4 fill-slate-950" />
                        Approve & Execute in Sandbox
                      </>
                    )}
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex h-96 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-[#111827] p-8 text-center">
                <Sparkles className="h-10 w-10 text-[#6366F1]" />
                <h3 className="mt-3 text-base font-bold text-white">
                  Test Generation Studio Ready
                </h3>
                <p className="mt-1 max-w-md text-xs text-[#94A3B8]">
                  Select a repository source file and function target on the left, choose a test suite type, and click Generate. TestForge will synthesize tests grounded in AST signatures.
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* =========================================================================
          SUB-TAB 3: EXECUTION RESULTS & 8-WAY FAILURE DIAGNOSTICIAN
          ========================================================================= */}
      {activeTab === "results" && (
        <div className="space-y-6">
          {/* History selector */}
          {history.length > 1 && (
            <div className="flex items-center gap-2 overflow-x-auto rounded-xl border border-slate-800 bg-[#111827] p-2.5">
              <span className="text-xs font-semibold text-slate-400 whitespace-nowrap pl-2">
                Execution History:
              </span>
              {history.map((run: any) => (
                <button
                  key={run.id}
                  onClick={() => setExecutionResult(run)}
                  className={`rounded-lg px-3 py-1 font-mono text-xs transition whitespace-nowrap ${
                    executionResult?.id === run.id
                      ? "bg-[#06B6D4] text-slate-950 font-bold"
                      : "bg-[#0B1020] text-slate-400 hover:text-white"
                  }`}
                >
                  #{run.id} • {run.target_symbol || run.target_file_path?.split("/").pop()} (
                  {run.execution_status})
                </button>
              ))}
            </div>
          )}

          {executionResult ? (
            <div className="space-y-6">
              {/* KPI Summary Cards */}
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Execution Status</div>
                  <div
                    className={`mt-1 flex items-center gap-1.5 text-lg font-bold uppercase ${
                      executionResult.execution_status === "passed"
                        ? "text-[#22C55E]"
                        : "text-[#EF4444]"
                    }`}
                  >
                    {executionResult.execution_status === "passed" ? (
                      <CheckCircle2 className="h-5 w-5" />
                    ) : (
                      <XCircle className="h-5 w-5" />
                    )}
                    {executionResult.execution_status}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Passed / Total Tests</div>
                  <div className="mt-1 font-mono text-2xl font-bold text-white">
                    {executionResult.passed_tests} / {executionResult.total_tests}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Sandbox Duration</div>
                  <div className="mt-1 font-mono text-2xl font-bold text-slate-200">
                    {executionResult.duration_ms} ms
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Estimated Coverage</div>
                  <div className="mt-1 font-mono text-2xl font-bold text-[#06B6D4]">
                    {executionResult.coverage_percent}%
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Sandbox Isolation Mode</div>
                  <div className="mt-1 text-xs font-semibold text-slate-300">
                    {executionResult.isolated_workspace_path?.startsWith("docker")
                      ? "Docker Container Isolation"
                      : "Restricted Subprocess Sandbox"}
                  </div>
                  <div className="text-[10px] text-slate-500">Zero host secrets exposed</div>
                </div>
              </div>

              {/* 8-Way Failure Diagnosis & Attribution Section */}
              {executionResult.execution_status !== "passed" && (
                <div className="rounded-2xl border border-[#EF4444]/40 bg-[#111827] p-5 shadow-xl">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                    <div className="flex items-center gap-2">
                      <AlertTriangle className="h-5 w-5 text-[#EF4444]" />
                      <h3 className="text-sm font-bold text-white">
                        8-Way Failure Diagnostician & Root Cause Attribution
                      </h3>
                    </div>

                    <div className="flex items-center gap-2">
                      {/* Attribution Badge */}
                      <span
                        className={`rounded-md px-2.5 py-1 text-xs font-bold uppercase ${
                          (executionResult.failure_analysis || "").includes("production_code_defect")
                            ? "bg-rose-500/20 text-rose-300 border border-rose-500/30"
                            : "bg-cyan-500/20 text-cyan-300 border border-cyan-500/30"
                        }`}
                      >
                        {(executionResult.failure_analysis || "").includes("production_code_defect")
                          ? "Attribution: Production Code Defect"
                          : "Attribution: Test Suite Issue"}
                      </span>
                    </div>
                  </div>

                  <div className="mt-4 space-y-3">
                    <div className="text-xs font-semibold text-slate-300">
                      Failure Diagnosis & Invariant Breakdown:
                    </div>
                    <p className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-[#0B1020] p-3 font-mono text-xs leading-relaxed text-slate-300">
                      {executionResult.failure_analysis || "No failure diagnosis captured."}
                    </p>
                  </div>

                  {executionResult.suggested_fix && (
                    <div className="mt-4 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-[#22C55E]">
                          Suggested Code Fix (Unified Diff):
                        </span>
                        <button
                          onClick={() => copySuggestedFix(executionResult.suggested_fix)}
                          className="flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[11px] text-slate-300 hover:text-white"
                        >
                          {copiedDiff ? (
                            <Check className="h-3 w-3 text-[#22C55E]" />
                          ) : (
                            <Copy className="h-3 w-3" />
                          )}
                          {copiedDiff ? "Copied" : "Copy Diff"}
                        </button>
                      </div>
                      <pre className="max-h-64 overflow-auto rounded-xl border border-slate-800 bg-[#0B1020] p-3 font-mono text-xs leading-relaxed text-[#22C55E]">
                        {executionResult.suggested_fix}
                      </pre>
                    </div>
                  )}
                </div>
              )}

              {/* Individual Test Cases Table */}
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="text-sm font-bold text-white">
                    Isolated Test Case Results (`{executionResult.target_file_path}`)
                  </h3>
                  <span className="font-mono text-[11px] text-slate-400">
                    Framework: {executionResult.framework}
                  </span>
                </div>

                <div className="space-y-2.5">
                  {(executionResult.results || []).map((r: any, idx: number) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-slate-800 bg-[#0B1020] p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          {r.status === "passed" ? (
                            <CheckCircle2 className="h-4 w-4 text-[#22C55E]" />
                          ) : (
                            <XCircle className="h-4 w-4 text-[#EF4444]" />
                          )}
                          <span className="font-mono text-xs font-semibold text-white">
                            {r.test_name}
                          </span>
                          <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-slate-300">
                            {r.category}
                          </span>
                        </div>
                        <span className="font-mono text-xs text-slate-400">
                          {r.execution_time_ms} ms
                        </span>
                      </div>
                      {r.error_output && (
                        <pre className="mt-2 overflow-x-auto rounded bg-[#EF4444]/10 p-2 font-mono text-[11px] text-[#EF4444]">
                          {r.error_output}
                        </pre>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Raw Sandbox Logs (stdout / stderr) */}
              <div className="rounded-2xl border border-slate-800 bg-[#0B1020] p-4">
                <div className="mb-2 flex items-center gap-2 text-xs font-semibold text-slate-400">
                  <Terminal className="h-4 w-4 text-[#06B6D4]" />
                  Actual Isolated Subprocess Output (`pytest -v --tb=short`)
                </div>
                <pre className="max-h-48 overflow-auto font-mono text-[11px] text-slate-300">
                  {executionResult.stdout || executionResult.stderr || "No console output recorded."}
                </pre>
              </div>
            </div>
          ) : (
            <div className="flex h-96 flex-col items-center justify-center rounded-2xl border border-slate-800 bg-[#111827] p-8 text-center">
              <Play className="h-10 w-10 text-slate-600" />
              <h3 className="mt-3 text-base font-bold text-white">No Test Executions Yet</h3>
              <p className="mt-1 max-w-md text-xs text-[#94A3B8]">
                Generate and approve a test suite in the Test Studio tab to view isolated execution diagnostics and metrics here.
              </p>
            </div>
          )}
        </div>
      )}

      {/* =========================================================================
          SUB-TAB 4: REGRESSION IMPACT HUB
          ========================================================================= */}
      {activeTab === "regression" && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
            <h3 className="text-sm font-bold text-white">
              Code Change Regression Radius & Call-Graph Tracing
            </h3>
            <p className="mt-1 text-xs text-[#94A3B8]">
              Enter modified repository files to trace all downstream calling functions using Tree-sitter call graphs, recommend existing tests to rerun, and generate targeted regression suites.
            </p>

            <div className="mt-4 space-y-3">
              <label className="block text-xs font-medium text-slate-300">
                Modified File Paths (comma or newline separated):
              </label>
              <textarea
                value={modifiedFilesInput}
                onChange={(e) => setModifiedFilesInput(e.target.value)}
                rows={3}
                placeholder="e.g., backend/app/services/chat_service.py, backend/app/rag/retriever.py"
                className="w-full rounded-xl border border-slate-800 bg-[#0B1020] p-3 font-mono text-xs text-white focus:border-[#F59E0B] focus:outline-none"
              />

              <button
                onClick={loadRegressionImpact}
                disabled={loadingRegression || !modifiedFilesInput.trim()}
                className="flex items-center gap-2 rounded-xl bg-[#F59E0B] px-5 py-2.5 text-xs font-bold text-slate-950 shadow-md hover:opacity-90 disabled:opacity-50"
              >
                {loadingRegression ? (
                  <>
                    <RefreshCw className="h-4 w-4 animate-spin" />
                    Tracing Call Graphs...
                  </>
                ) : (
                  <>
                    <GitBranch className="h-4 w-4" />
                    Analyze Regression Impact
                  </>
                )}
              </button>
            </div>
          </div>

          {regressionData && (
            <div className="space-y-6">
              {/* Impact Verdict Banner */}
              <div
                className={`flex items-center justify-between rounded-2xl border p-5 ${
                  regressionData.impact_verdict === "High Impact"
                    ? "border-red-500/40 bg-red-950/20 text-red-300"
                    : regressionData.impact_verdict === "Moderate Impact"
                    ? "border-amber-500/40 bg-amber-950/20 text-amber-300"
                    : "border-green-500/40 bg-green-950/20 text-green-300"
                }`}
              >
                <div className="flex items-center gap-3">
                  <ShieldAlert className="h-6 w-6" />
                  <div>
                    <div className="text-sm font-bold">
                      Regression Verdict: {regressionData.impact_verdict}
                    </div>
                    <div className="text-xs opacity-90">
                      {regressionData.directly_modified_symbols_count} directly modified symbols •{" "}
                      {regressionData.downstream_affected_symbols_count} downstream affected symbols
                    </div>
                  </div>
                </div>

                <div className="font-mono text-xs font-bold">
                  {regressionData.recommended_tests_to_rerun_count} Tests to Rerun
                </div>
              </div>

              {/* Call-Graph Tracing: Directly Modified vs Downstream */}
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                {/* Directly Modified Symbols */}
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                  <h4 className="text-xs font-bold uppercase text-slate-300">
                    Directly Modified Symbols ({regressionData.directly_modified_symbols_count})
                  </h4>
                  <div className="mt-3 space-y-2">
                    {regressionData.directly_modified_symbols.map((s: any, i: number) => (
                      <div
                        key={i}
                        className="rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-bold text-white">{s.symbol_name}</span>
                          <span className="text-[10px] text-slate-400">{s.symbol_type}</span>
                        </div>
                        <div className="mt-1 font-mono text-[11px] text-[#06B6D4]">
                          {s.file_path}:L{s.start_line}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Downstream Affected Symbols */}
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                  <h4 className="text-xs font-bold uppercase text-slate-300">
                    Downstream Affected Symbols ({regressionData.downstream_affected_symbols_count})
                  </h4>
                  <div className="mt-3 space-y-2">
                    {regressionData.downstream_affected_symbols.length === 0 ? (
                      <div className="text-xs text-slate-500">
                        No downstream callers detected via AST call graph.
                      </div>
                    ) : (
                      regressionData.downstream_affected_symbols.map((s: any, i: number) => (
                        <div
                          key={i}
                          className="rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-bold text-white">{s.symbol_name}</span>
                            <span className="text-[10px] text-amber-400">
                              Calls: {s.depends_on?.join(", ")}
                            </span>
                          </div>
                          <div className="mt-1 font-mono text-[11px] text-slate-400">
                            {s.file_path}:L{s.start_line}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>

              {/* Recommended Existing Tests to Rerun */}
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <h4 className="text-xs font-bold uppercase text-[#22C55E]">
                  Recommended Existing Tests to Rerun ({regressionData.recommended_tests_to_rerun_count})
                </h4>
                <div className="mt-3 space-y-2">
                  {regressionData.recommended_tests_to_rerun.length === 0 ? (
                    <div className="text-xs text-slate-500">
                      No existing test suites cover these modified symbols.
                    </div>
                  ) : (
                    regressionData.recommended_tests_to_rerun.map((t: any, i: number) => (
                      <div
                        key={i}
                        className="flex flex-wrap items-center justify-between rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs"
                      >
                        <div className="flex items-center gap-2">
                          <CheckCircle2 className="h-4 w-4 text-[#22C55E]" />
                          <span className="font-mono text-white">{t.test_file_path}</span>
                          <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-slate-300">
                            Priority: {t.priority}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-400">
                          Targets: {t.targeted_symbols?.join(", ")}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>

              {/* Missing Regression Suites with One-Click Studio Generation */}
              {regressionData.missing_regression_suites &&
                regressionData.missing_regression_suites.length > 0 && (
                  <div className="rounded-2xl border border-amber-500/30 bg-[#111827] p-5">
                    <h4 className="text-xs font-bold uppercase text-amber-400">
                      Missing Regression Protection ({regressionData.missing_regression_suites.length})
                    </h4>
                    <p className="mt-1 text-xs text-[#94A3B8]">
                      These directly modified symbols currently lack test coverage. Generate regression suites to protect against regression defects:
                    </p>

                    <div className="mt-3 space-y-2">
                      {regressionData.missing_regression_suites.map((m: any, i: number) => (
                        <div
                          key={i}
                          className="flex flex-wrap items-center justify-between rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs"
                        >
                          <div>
                            <span className="font-mono font-bold text-white">{m.symbol_name}</span>
                            <span className="ml-2 font-mono text-[11px] text-slate-400">
                              ({m.file_path})
                            </span>
                            <div className="text-[11px] text-[#94A3B8]">{m.reason}</div>
                          </div>

                          <button
                            onClick={() =>
                              navigateToStudioWithTarget(m.file_path, m.symbol_name, "regression")
                            }
                            className="flex items-center gap-1 rounded-lg bg-[#6366F1] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#5558E6]"
                          >
                            <Sparkles className="h-3.5 w-3.5" />
                            Generate Regression Suite →
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
            </div>
          )}
        </div>
      )}

      {/* =========================================================================
          SUB-TAB 5: TEST QUALITY AUDITOR
          ========================================================================= */}
      {activeTab === "auditor" && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-[#111827] p-5">
            <div>
              <h3 className="text-sm font-bold text-white">
                Existing Test Suite Quality & Anti-Pattern Auditor
              </h3>
              <p className="text-xs text-[#94A3B8]">
                Scans existing tests for weak assertions (`assert True`), empty test bodies, tests without assertions, unverified mocking, and duplicate test logic.
              </p>
            </div>

            <button
              onClick={loadTestAudit}
              disabled={loadingAudit}
              className="flex items-center gap-1.5 rounded-xl bg-[#EC4899] px-4 py-2.5 text-xs font-bold text-white shadow-md hover:bg-[#D93688] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingAudit ? "animate-spin" : ""}`} />
              Run Test Quality Audit
            </button>
          </div>

          {loadingAudit ? (
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-12 text-center text-sm text-slate-400">
              <RefreshCw className="mx-auto mb-2 h-6 w-6 animate-spin text-[#EC4899]" />
              Auditing test suite anti-patterns and assertions across repository...
            </div>
          ) : auditData ? (
            <div className="space-y-6">
              {/* Score & Summary KPIs */}
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Test Quality Score</div>
                  <div
                    className={`mt-1 font-mono text-3xl font-bold ${
                      auditData.test_quality_score >= 85
                        ? "text-[#22C55E]"
                        : auditData.test_quality_score >= 65
                        ? "text-[#F59E0B]"
                        : "text-[#EF4444]"
                    }`}
                  >
                    {auditData.test_quality_score} / 100
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Test Files / Tests Audited</div>
                  <div className="mt-1 font-mono text-2xl font-bold text-white">
                    {auditData.total_test_files_audited} / {auditData.total_tests_audited}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Total Issues Detected</div>
                  <div className="mt-1 font-mono text-2xl font-bold text-[#EC4899]">
                    {auditData.total_issues_found}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-4">
                  <div className="text-xs text-[#94A3B8]">Severity Breakdown</div>
                  <div className="mt-1 flex items-center gap-1.5 font-mono text-xs font-bold">
                    <span className="rounded bg-red-950/80 px-2 py-0.5 text-red-400">
                      Crit: {auditData.severity_breakdown?.critical ?? 0}
                    </span>
                    <span className="rounded bg-amber-950/80 px-2 py-0.5 text-amber-400">
                      High: {auditData.severity_breakdown?.high ?? 0}
                    </span>
                    <span className="rounded bg-blue-950/80 px-2 py-0.5 text-blue-400">
                      Med: {auditData.severity_breakdown?.medium ?? 0}
                    </span>
                  </div>
                </div>
              </div>

              {/* Category Filter Pills */}
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-[#111827] p-3">
                <span className="text-xs font-semibold text-slate-400">Category Filter:</span>
                {[
                  "all",
                  "weak_assertion",
                  "no_assertions",
                  "empty_test",
                  "missing_exception_check",
                  "excessive_mocking",
                  "duplicate_test",
                ].map((cat) => (
                  <button
                    key={cat}
                    onClick={() => setAuditFilter(cat)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                      auditFilter === cat
                        ? "bg-[#EC4899] text-white font-bold"
                        : "bg-[#0B1020] text-slate-400 hover:text-white"
                    }`}
                  >
                    {cat.replace("_", " ")}
                  </button>
                ))}
              </div>

              {/* Audit Findings List */}
              <div className="space-y-3">
                {(auditData.findings || [])
                  .filter((f: any) => auditFilter === "all" || f.issue_type === auditFilter)
                  .map((finding: any, idx: number) => (
                    <div
                      key={idx}
                      className="rounded-2xl border border-slate-800 bg-[#111827] p-4 transition hover:border-slate-700"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span
                            className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                              finding.severity === "critical"
                                ? "bg-red-500/20 text-red-400"
                                : finding.severity === "high"
                                ? "bg-amber-500/20 text-amber-400"
                                : "bg-blue-500/20 text-blue-400"
                            }`}
                          >
                            {finding.severity}
                          </span>
                          <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-400">
                            {finding.issue_type}
                          </span>
                          <h4 className="text-xs font-bold text-white">{finding.title}</h4>
                        </div>

                        <button
                          onClick={() =>
                            onInspectFile(finding.file_path, finding.line_number, finding.line_number + 5)
                          }
                          className="rounded-lg border border-slate-700 bg-[#0B1020] px-2.5 py-1 font-mono text-[11px] text-[#06B6D4] hover:border-[#06B6D4]"
                        >
                          {finding.file_path}:L{finding.line_number}
                        </button>
                      </div>

                      <p className="mt-2 text-xs leading-relaxed text-[#94A3B8]">
                        {finding.description}
                      </p>

                      {finding.code_snippet && (
                        <pre className="mt-2 rounded-lg bg-[#0B1020] p-2 font-mono text-[11px] text-slate-300">
                          {finding.code_snippet}
                        </pre>
                      )}

                      <div className="mt-2.5 rounded-xl border border-slate-800 bg-[#0B1020] p-2.5 text-xs text-[#22C55E]">
                        <span className="font-semibold">Recommended Fix: </span>
                        {finding.recommendation}
                      </div>
                    </div>
                  ))}
              </div>
            </div>
          ) : (
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-8 text-center text-xs text-slate-400">
              Click &quot;Run Test Quality Audit&quot; above to inspect the repository test files for anti-patterns and quality smells.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
