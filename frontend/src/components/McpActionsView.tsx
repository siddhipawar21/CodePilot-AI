"use client";

import React, { useState, useEffect } from "react";
import {
  ShieldCheck,
  GitPullRequest,
  GitCommit,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Play,
  BookOpen,
  RefreshCw,
  FileCode,
  Clock,
  Sparkles,
  Webhook,
} from "lucide-react";
import { api } from "@/lib/api";

interface McpAndWorkflowsProps {
  mode: "onboarding" | "github_actions" | "change_intelligence";
  repositoryId: number;
  repositoryName: string;
  onInspectFile: (filePath: string, startLine?: number, endLine?: number) => void;
}

export default function McpActionsView({
  mode,
  repositoryId,
  repositoryName,
  onInspectFile,
}: McpAndWorkflowsProps) {
  // -------------------------------------------------------------------------
  // PAGE 6: DEVELOPER ONBOARDING STATE
  // -------------------------------------------------------------------------
  const [expLevel, setExpLevel] = useState("Intermediate");
  const [prefLang, setPrefLang] = useState("Python");
  const [interestArea, setInterestArea] = useState("RAG & Vector Search");
  const [contribType, setContribType] = useState("Feature Development");
  const [generatingGuide, setGeneratingGuide] = useState(false);
  const [activeGuide, setActiveGuide] = useState<any>(null);

  // -------------------------------------------------------------------------
  // PAGE 8: GITHUB MCP ACTIONS & APPROVALS STATE
  // -------------------------------------------------------------------------
  const [mcpTools, setMcpTools] = useState<any[]>([]);
  const [selectedTool, setSelectedTool] = useState("list_issues");
  const [issueTitle, setIssueTitle] = useState(
    "Add incremental AST symbol caching for large monorepos"
  );
  const [issueBody, setIssueBody] = useState(
    "Identified during CodePilot AI architecture analysis. Caching parsed symbol tables by SHA-256 hash reduces re-indexing time."
  );
  const [prTitle, setPrTitle] = useState(
    "feat(rag): improve citation line boundary validation and hybrid scoring"
  );
  const [prHead, setPrHead] = useState("feat/hybrid-qdrant-rag");
  const [searchQuery, setSearchQuery] = useState("authentication and security");
  const [invokingTool, setInvokingTool] = useState(false);
  const [toolOutput, setToolOutput] = useState<any>(null);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [actionLogs, setActionLogs] = useState<any[]>([]);
  const [processingApprovalId, setProcessingApprovalId] = useState<number | null>(null);

  // -------------------------------------------------------------------------
  // PAGE 9: CHANGE INTELLIGENCE STATE
  // -------------------------------------------------------------------------
  const [syncEvents, setSyncEvents] = useState<any[]>([]);
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    if (!repositoryId) return;
    if (mode === "onboarding") {
      api.listOnboardingGuides(repositoryId).then((res) => {
        if (res.guides && res.guides.length > 0) {
          setActiveGuide(res.guides[0]);
        } else {
          handleGenerateOnboarding();
        }
      });
    } else if (mode === "github_actions") {
      api.listMcpTools().then((res) => setMcpTools(res.tools || []));
      refreshMcpData();
    } else if (mode === "change_intelligence") {
      api.listSyncEvents(repositoryId).then((res) => setSyncEvents(res.events || []));
    }
  }, [mode, repositoryId]);

  const refreshMcpData = async () => {
    if (!repositoryId) return;
    const [apprRes, logRes] = await Promise.all([
      api.listApprovals(repositoryId),
      api.listMcpLogs(repositoryId),
    ]);
    setApprovals(apprRes.approvals || []);
    setActionLogs(logRes.logs || []);
  };

  const handleGenerateOnboarding = async () => {
    if (!repositoryId) return;
    setGeneratingGuide(true);
    try {
      const guide = await api.generateOnboarding({
        repository_id: repositoryId,
        experience_level: expLevel,
        preferred_language: prefLang,
        area_of_interest: interestArea,
        contribution_type: contribType,
      });
      setActiveGuide(guide);
    } catch (err) {
      console.error("Failed generating onboarding guide:", err);
    } finally {
      setGeneratingGuide(false);
    }
  };

  const handleInvokeMcpTool = async () => {
    if (!repositoryId) return;
    setInvokingTool(true);
    try {
      let args: Record<string, any> = {};
      if (selectedTool === "create_issue") {
        args = {
          title: issueTitle,
          body: issueBody,
          labels: ["codepilot-ai", "enhancement"],
        };
      } else if (selectedTool === "prepare_pull_request") {
        args = {
          title: prTitle,
          body: issueBody,
          head_branch: prHead,
          base_branch: "main",
        };
      } else if (selectedTool === "search_repository") {
        args = { query: searchQuery, top_k: 5 };
      } else if (selectedTool === "get_issue_details") {
        args = { issue_number: 101 };
      }
      const res = await api.invokeMcpTool(repositoryId, selectedTool, args);
      setToolOutput(res);
      await refreshMcpData();
    } catch (err: any) {
      setToolOutput({ error: err.message });
    } finally {
      setInvokingTool(false);
    }
  };

  const handleApprovalDecision = async (
    approvalId: number,
    decision: "approve" | "reject"
  ) => {
    setProcessingApprovalId(approvalId);
    try {
      const res = await api.submitApprovalDecision(
        approvalId,
        decision,
        decision === "approve"
          ? "Approved by developer in CodePilot AI MCP Console"
          : "Rejected by developer"
      );
      setToolOutput(res);
      await refreshMcpData();
    } catch (err) {
      console.error("Approval decision error:", err);
    } finally {
      setProcessingApprovalId(null);
    }
  };

  const handleTriggerSync = async () => {
    if (!repositoryId) return;
    setSyncing(true);
    try {
      await api.triggerSync(repositoryId);
      const res = await api.listSyncEvents(repositoryId);
      setSyncEvents(res.events || []);
    } catch (err) {
      console.error("Sync failed:", err);
    } finally {
      setSyncing(false);
    }
  };

  // =========================================================================
  // RENDER PAGE 6: DEVELOPER ONBOARDING
  // =========================================================================
  if (mode === "onboarding") {
    return (
      <div className="space-y-6">
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#F59E0B]/15 text-[#F59E0B]">
              <BookOpen className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white">
                Personalized Developer Onboarding Generator
              </h2>
              <p className="text-xs text-[#94A3B8]">
                Generate a customized learning sequence, architecture walkthrough, and starter contribution roadmap for `{repositoryName}`.
              </p>
            </div>
          </div>

          <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <label className="block text-xs font-medium text-[#94A3B8]">
                Experience Level
              </label>
              <select
                value={expLevel}
                onChange={(e) => setExpLevel(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2.5 text-xs text-white"
              >
                <option>Beginner</option>
                <option>Intermediate</option>
                <option>Senior / Staff Engineer</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-[#94A3B8]">
                Preferred Language
              </label>
              <select
                value={prefLang}
                onChange={(e) => setPrefLang(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2.5 text-xs text-white"
              >
                <option>Python</option>
                <option>TypeScript</option>
                <option>JavaScript</option>
                <option>Go / Java</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-[#94A3B8]">
                Area of Interest
              </label>
              <select
                value={interestArea}
                onChange={(e) => setInterestArea(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2.5 text-xs text-white"
              >
                <option>RAG & Vector Search</option>
                <option>Backend API & Database</option>
                <option>Frontend UI & Architecture Graph</option>
                <option>MCP Tools & Security</option>
                <option>TestForge & QA Automation</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-[#94A3B8]">
                Desired Contribution
              </label>
              <select
                value={contribType}
                onChange={(e) => setContribType(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2.5 text-xs text-white"
              >
                <option>Feature Development</option>
                <option>Bug Fix & Reliability</option>
                <option>Unit & Integration Testing</option>
                <option>Documentation & Onboarding</option>
              </select>
            </div>
            <div className="flex items-end">
              <button
                onClick={handleGenerateOnboarding}
                disabled={generatingGuide}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#6366F1] py-2.5 text-xs font-bold text-white shadow-lg hover:bg-[#5558E6] disabled:opacity-50"
              >
                {generatingGuide ? (
                  <>
                    <RefreshCw className="h-4 w-4 animate-spin" />
                    Generating...
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    Generate Guide
                  </>
                )}
              </button>
            </div>
          </div>
        </div>

        {activeGuide && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            {/* Left 2 cols: Overview, Learning Sequence, Starter Contributions */}
            <div className="space-y-6 lg:col-span-2">
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-6">
                <h3 className="text-base font-bold text-white">
                  Project Overview & Architecture Walkthrough
                </h3>
                <p className="mt-2 text-xs leading-relaxed text-slate-300">
                  {activeGuide.overview}
                </p>
                <p className="mt-3 text-xs leading-relaxed text-[#94A3B8]">
                  {activeGuide.architecture_explanation}
                </p>

                <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {(activeGuide.execution_flow || []).map((ef: any) => (
                    <div
                      key={ef.step}
                      className="rounded-xl border border-slate-800 bg-[#0B1020] p-3.5"
                    >
                      <span className="font-mono text-[10px] font-bold text-[#06B6D4]">
                        EXECUTION STEP 0{ef.step}
                      </span>
                      <div className="mt-1 text-xs font-bold text-white">
                        {ef.title}
                      </div>
                      <p className="mt-1 text-xs text-[#94A3B8]">{ef.detail}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-6">
                <h3 className="text-base font-bold text-white">
                  Recommended Learning Sequence ({activeGuide.experience_level})
                </h3>
                <div className="mt-4 space-y-3">
                  {(activeGuide.learning_sequence || []).map((ls: any, i: number) => (
                    <div
                      key={i}
                      className="rounded-xl border border-slate-800 bg-[#0B1020] p-4"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-[#6366F1]">
                          {ls.phase}
                        </span>
                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                          {ls.duration}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs text-slate-200">{ls.focus}</p>
                      <p className="mt-1 text-xs text-[#94A3B8]">{ls.level_note}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-6">
                <h3 className="text-base font-bold text-white">
                  Tailored First Contribution Opportunities ({activeGuide.contribution_type})
                </h3>
                <div className="mt-4 space-y-3">
                  {(activeGuide.starter_tasks || []).map((task: any) => (
                    <div
                      key={task.id}
                      className="rounded-xl border border-slate-800 bg-[#0B1020] p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="text-xs font-bold text-white">
                          {task.title}
                        </h4>
                        <span className="rounded-full bg-[#22C55E]/15 px-2.5 py-0.5 text-[10px] font-semibold text-[#22C55E]">
                          {task.difficulty}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs text-[#94A3B8]">
                        {task.description}
                      </p>
                      <button
                        onClick={() =>
                          onInspectFile(task.target_file, 1, 45)
                        }
                        className="mt-2 inline-flex items-center gap-1.5 font-mono text-xs text-[#06B6D4] hover:underline"
                      >
                        <FileCode className="h-3.5 w-3.5" />
                        Inspect {task.target_file} (Lines {task.lines})
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Right Col: Setup Steps & Important Cited Files */}
            <div className="space-y-6">
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <h3 className="text-sm font-bold text-white">
                  Development Setup Checklist
                </h3>
                <div className="mt-3 space-y-2.5">
                  {(activeGuide.setup_steps || []).map((st: string, i: number) => (
                    <div
                      key={i}
                      className="rounded-lg border border-slate-800 bg-[#0B1020] p-2.5 font-mono text-xs text-slate-300"
                    >
                      {st}
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <h3 className="text-sm font-bold text-white">
                  Must-Read Files (Source Citations)
                </h3>
                <div className="mt-3 space-y-2">
                  {(activeGuide.important_files || []).map((f: any, idx: number) => (
                    <button
                      key={idx}
                      onClick={() =>
                        onInspectFile(f.file_path, f.start_line, f.end_line)
                      }
                      className="flex w-full flex-col items-start rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-left transition hover:border-[#06B6D4]"
                    >
                      <div className="flex w-full items-center justify-between">
                        <span className="truncate font-mono text-xs font-semibold text-white">
                          {f.file_path}
                        </span>
                        <span className="rounded bg-[#6366F1]/20 px-1.5 py-0.5 font-mono text-[10px] text-[#6366F1]">
                          L{f.start_line}–L{f.end_line}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-[#94A3B8]">{f.reason}</p>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    );
  }

  // =========================================================================
  // RENDER PAGE 8: GITHUB MCP ACTIONS & HUMAN APPROVAL WORKFLOW
  // =========================================================================
  if (mode === "github_actions") {
    const isWriteTool =
      selectedTool === "create_issue" || selectedTool === "prepare_pull_request";

    return (
      <div className="space-y-6">
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#6366F1]/15 text-[#6366F1]">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white">
                Model Context Protocol (MCP) GitHub Tools & Human Approval Center
              </h2>
              <p className="text-xs text-[#94A3B8]">
                Every write operation follows the strict 6-step approval sequence: Request → Prepare → Show Proposed Diff → Approve/Reject → Execute → Honest Result.
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left 5 cols: MCP Tool Invoker */}
          <div className="space-y-6 lg:col-span-5">
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="text-sm font-bold text-white">
                1. Invoke MCP Repository Tool
              </h3>

              <div className="mt-4 space-y-3">
                <div>
                  <label className="block text-xs font-medium text-[#94A3B8]">
                    Select Registered MCP Tool ({mcpTools.length} available)
                  </label>
                  <select
                    value={selectedTool}
                    onChange={(e) => setSelectedTool(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2.5 font-mono text-xs text-white"
                  >
                    {mcpTools.map((t) => (
                      <option key={t.name} value={t.name}>
                        {t.name} ({t.action_type.toUpperCase()}
                        {t.requires_approval ? " • APPROVAL REQUIRED" : ""})
                      </option>
                    ))}
                  </select>
                </div>

                {selectedTool === "search_repository" && (
                  <div>
                    <label className="block text-xs font-medium text-[#94A3B8]">
                      Search Query
                    </label>
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2 text-xs text-white"
                    />
                  </div>
                )}

                {selectedTool === "create_issue" && (
                  <>
                    <div>
                      <label className="block text-xs font-medium text-[#94A3B8]">
                        Proposed Issue Title
                      </label>
                      <input
                        type="text"
                        value={issueTitle}
                        onChange={(e) => setIssueTitle(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2 text-xs text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#94A3B8]">
                        Proposed Issue Body
                      </label>
                      <textarea
                        rows={3}
                        value={issueBody}
                        onChange={(e) => setIssueBody(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs text-white"
                      />
                    </div>
                  </>
                )}

                {selectedTool === "prepare_pull_request" && (
                  <>
                    <div>
                      <label className="block text-xs font-medium text-[#94A3B8]">
                        Draft Pull Request Title
                      </label>
                      <input
                        type="text"
                        value={prTitle}
                        onChange={(e) => setPrTitle(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2 text-xs text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#94A3B8]">
                        Source Branch → Base Branch (`main`)
                      </label>
                      <input
                        type="text"
                        value={prHead}
                        onChange={(e) => setPrHead(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-800 bg-[#0B1020] px-3 py-2 font-mono text-xs text-white"
                      />
                    </div>
                  </>
                )}

                <button
                  onClick={handleInvokeMcpTool}
                  disabled={invokingTool}
                  className={`flex w-full items-center justify-center gap-2 rounded-xl py-3 text-xs font-bold shadow-lg transition ${
                    isWriteTool
                      ? "bg-[#F59E0B] text-slate-950 hover:opacity-95"
                      : "bg-[#6366F1] text-white hover:bg-[#5558E6]"
                  }`}
                >
                  {invokingTool ? (
                    <>
                      <RefreshCw className="h-4 w-4 animate-spin" />
                      Running MCP Tool...
                    </>
                  ) : isWriteTool ? (
                    <>
                      <ShieldCheck className="h-4 w-4" />
                      Prepare Write Action Proposal (Requires Approval)
                    </>
                  ) : (
                    <>
                      <Play className="h-4 w-4" />
                      Execute Read Tool (`{selectedTool}`)
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Tool Response Preview */}
            {toolOutput && (
              <div className="rounded-2xl border border-slate-800 bg-[#0B1020] p-4">
                <div className="mb-2 text-xs font-bold uppercase tracking-wider text-[#06B6D4]">
                  Latest MCP Response Payload
                </div>
                <pre className="max-h-72 overflow-auto font-mono text-[11px] text-slate-200">
                  {JSON.stringify(toolOutput, null, 2)}
                </pre>
              </div>
            )}
          </div>

          {/* Right 7 cols: Human-in-the-Loop Approval Queue & Audit Log */}
          <div className="space-y-6 lg:col-span-7">
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="text-sm font-bold text-white">
                2. Human-in-the-Loop Approval Gate ({approvals.length} Proposals)
              </h3>
              <p className="mt-1 text-xs text-[#94A3B8]">
                Write tools never execute until explicitly approved below. If `GITHUB_TOKEN` is not configured, approving a remote GitHub write action honestly reports the 401 API error.
              </p>

              <div className="mt-4 space-y-4">
                {approvals.length === 0 ? (
                  <div className="rounded-xl border border-slate-800 bg-[#0B1020] p-6 text-center text-xs text-slate-400">
                    No write proposals queued yet. Select `create_issue` or `prepare_pull_request` on the left to prepare a proposal.
                  </div>
                ) : (
                  approvals.map((appr) => (
                    <div
                      key={appr.approval_id}
                      className="rounded-xl border border-slate-800 bg-[#0B1020] p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-[#06B6D4]">
                            #{appr.approval_id} • {appr.tool_name}
                          </span>
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                              appr.approval_status === "pending"
                                ? "bg-[#F59E0B]/15 text-[#F59E0B]"
                                : appr.action_status === "executed"
                                ? "bg-[#22C55E]/15 text-[#22C55E]"
                                : "bg-[#EF4444]/15 text-[#EF4444]"
                            }`}
                          >
                            {appr.approval_status} / {appr.action_status}
                          </span>
                        </div>

                        {appr.approval_status === "pending" && (
                          <div className="flex items-center gap-2">
                            <button
                              onClick={() =>
                                handleApprovalDecision(appr.approval_id, "approve")
                              }
                              disabled={processingApprovalId === appr.approval_id}
                              className="flex items-center gap-1 rounded-lg bg-[#22C55E] px-3 py-1.5 text-xs font-bold text-slate-950 hover:opacity-90"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Approve & Execute
                            </button>
                            <button
                              onClick={() =>
                                handleApprovalDecision(appr.approval_id, "reject")
                              }
                              disabled={processingApprovalId === appr.approval_id}
                              className="flex items-center gap-1 rounded-lg bg-[#EF4444] px-3 py-1.5 text-xs font-bold text-white hover:opacity-90"
                            >
                              <XCircle className="h-3.5 w-3.5" />
                              Reject
                            </button>
                          </div>
                        )}
                      </div>

                      <div className="mt-2 text-xs font-medium text-white">
                        {appr.summary}
                      </div>

                      <pre className="mt-2 overflow-x-auto rounded-lg border border-slate-800 bg-[#111827] p-3 font-mono text-[11px] text-slate-300">
                        {appr.diff_preview}
                      </pre>

                      {appr.error_message && (
                        <div className="mt-2 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 p-2.5 text-xs text-[#EF4444]">
                          <span className="font-bold">Actual GitHub API Result: </span>
                          {appr.error_message}
                        </div>
                      )}
                      {appr.execution_result &&
                        appr.action_status === "rejected" && (
                          <div className="mt-2 rounded-lg border border-slate-700 bg-slate-800/50 p-2 text-xs text-slate-300">
                            {appr.execution_result.message}
                          </div>
                        )}
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Action Audit Log */}
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="text-sm font-bold text-white">
                MCP Execution Audit Log ({actionLogs.length} events)
              </h3>
              <div className="mt-3 max-h-60 space-y-2 overflow-y-auto">
                {actionLogs.map((log) => (
                  <div
                    key={log.id}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#0B1020] px-3 py-2 text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-white">
                        {log.tool_name}
                      </span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase text-slate-400">
                        {log.action_type}
                      </span>
                    </div>
                    <span
                      className={`font-mono text-[11px] ${
                        log.status === "executed"
                          ? "text-[#22C55E]"
                          : log.status === "pending_approval"
                          ? "text-[#F59E0B]"
                          : "text-[#EF4444]"
                      }`}
                    >
                      {log.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // =========================================================================
  // RENDER PAGE 9: CHANGE INTELLIGENCE & REPOSITORY SYNCHRONIZATION
  // =========================================================================
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-[#111827] p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#22C55E]/15 text-[#22C55E]">
            <GitCommit className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">
              Change Intelligence & Repository Synchronization
            </h2>
            <p className="text-xs text-[#94A3B8]">
              Track new commits, diff changed files, identify added/removed functions & modified classes, update Qdrant vectors, and analyze architectural impact.
            </p>
          </div>
        </div>

        <button
          onClick={handleTriggerSync}
          disabled={syncing}
          className="flex items-center gap-2 rounded-xl bg-[#6366F1] px-5 py-2.5 text-xs font-bold text-white shadow-lg hover:bg-[#5558E6] disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
          {syncing ? "Diffing AST & Updating Qdrant..." : "Synchronize Repository Now"}
        </button>
      </div>

      <div className="space-y-4">
        {syncEvents.map((evt) => (
          <div
            key={evt.id}
            className="rounded-2xl border border-slate-800 bg-[#111827] p-6"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2.5">
                <span className="rounded-full bg-[#22C55E]/15 px-2.5 py-0.5 font-mono text-xs font-bold text-[#22C55E]">
                  {evt.status.toUpperCase()}
                </span>
                <span className="font-mono text-xs text-slate-300">
                  Commit:{" "}
                  <strong className="text-white">
                    {(evt.new_commit_sha || "").slice(0, 7)}
                  </strong>
                </span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-[#06B6D4]">
                  Trigger: {evt.trigger_source}
                </span>
              </div>
              <span className="font-mono text-xs text-slate-400">
                {evt.chunks_updated} Qdrant chunks synchronized
              </span>
            </div>

            <p className="mt-3 text-sm font-medium text-white">
              {evt.change_summary}
            </p>
            <div className="mt-2 rounded-xl border border-[#6366F1]/30 bg-[#0B1020] p-3.5 text-xs text-slate-300">
              <strong className="text-[#06B6D4]">Architectural Impact Analysis: </strong>
              {evt.architecture_impact}
            </div>

            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="rounded-xl border border-slate-800 bg-[#0B1020] p-3.5">
                <div className="text-xs font-semibold text-slate-400">
                  Changed / Verified Files
                </div>
                <div className="mt-2 space-y-1">
                  {(evt.changed_files || []).map((cf: any, i: number) => (
                    <div
                      key={i}
                      className="flex items-center justify-between font-mono text-[11px]"
                    >
                      <span className="truncate text-slate-200">{cf.file_path}</span>
                      <span className="text-[#22C55E]">{cf.change_type}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-[#0B1020] p-3.5">
                <div className="text-xs font-semibold text-slate-400">
                  Tracked Symbols & Classes
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {[...(evt.added_symbols || []), ...(evt.modified_classes || [])]
                    .slice(0, 8)
                    .map((sym: string, i: number) => (
                      <span
                        key={i}
                        className="rounded border border-slate-700 bg-[#111827] px-2 py-0.5 font-mono text-[11px] text-[#06B6D4]"
                      >
                        {sym}
                      </span>
                    ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-[#0B1020] p-3.5">
                <div className="text-xs font-semibold text-slate-400">
                  Affected Downstream Modules
                </div>
                <div className="mt-2 space-y-1">
                  {(evt.affected_modules || []).map((mod: string, i: number) => (
                    <div key={i} className="truncate font-mono text-[11px] text-slate-300">
                      → {mod}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
