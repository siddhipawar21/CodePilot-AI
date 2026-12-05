"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  Bot,
  Sparkles,
  Send,
  CheckCircle2,
  XCircle,
  ShieldCheck,
  AlertTriangle,
  FileDiff,
  FlaskConical,
  GitPullRequest,
  Lock,
  Play,
  RefreshCw,
  FileCode,
  Layers,
  Clock,
} from "lucide-react";
import { api } from "@/lib/api";

interface CodePilotAgentViewProps {
  repositoryId: number;
  repositoryName: string;
  onInspectFile: (filePath: string, startLine?: number, endLine?: number) => void;
  onNavigateToMcp?: () => void;
}

const DEMO_PROMPTS = [
  "Fix the identified issue and add regression tests.",
  "Add Google authentication to this project.",
  "Add strict input validation guard and unit tests to the core service.",
];

function DiffHighlighter({ diff }: { diff: string }) {
  if (!diff) {
    return <div className="p-4 text-xs text-slate-400">No unified diff lines generated.</div>;
  }
  return (
    <pre className="max-h-[380px] overflow-auto rounded-xl border border-slate-800 bg-[#060913] p-3 font-mono text-[11px] leading-relaxed">
      {diff.split("\n").map((line, idx) => {
        let cls = "text-slate-300";
        if (line.startsWith("+") && !line.startsWith("+++")) cls = "bg-[#22C55E]/15 text-[#4ADE80]";
        else if (line.startsWith("-") && !line.startsWith("---")) cls = "bg-[#EF4444]/15 text-[#F87171]";
        else if (line.startsWith("@@")) cls = "text-[#06B6D4] font-semibold";
        else if (line.startsWith("---") || line.startsWith("+++")) cls = "text-amber-300 font-semibold";
        return (
          <div key={idx} className={`px-2 ${cls}`}>
            {line || " "}
          </div>
        );
      })}
    </pre>
  );
}

export default function CodePilotAgentView({
  repositoryId,
  repositoryName,
  onInspectFile,
  onNavigateToMcp,
}: CodePilotAgentViewProps) {
  const [prompt, setPrompt] = useState("");
  const [tasks, setTasks] = useState<any[]>([]);
  const [activeTask, setActiveTask] = useState<any>(null);
  const [busyAction, setBusyAction] = useState<string>("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reviewerNote, setReviewerNote] = useState("");
  const [headBranch, setHeadBranch] = useState("feat/codepilot-agent-patch");

  const loadTasks = useCallback(async () => {
    if (!repositoryId) return;
    try {
      const res = await api.listAgentTasks(repositoryId, 15);
      const list = res.tasks || [];
      setTasks(list);
      if (list.length > 0) {
        setActiveTask((prev: any) => prev ?? list[0]);
      }
    } catch (err) {
      console.error("Failed loading agent tasks:", err);
    }
  }, [repositoryId]);

  useEffect(() => {
    setActiveTask(null);
    loadTasks();
  }, [loadTasks]);

  const handleStartTask = async (customPrompt?: string) => {
    const taskPrompt = (customPrompt ?? prompt).trim();
    if (!taskPrompt || !repositoryId) return;
    setPrompt(taskPrompt);
    setBusyAction("planning");
    setError("");
    setNotice("");
    try {
      const created = await api.createAgentTask({
        repository_id: repositoryId,
        task_prompt: taskPrompt,
        use_llm: false,
      });
      setActiveTask(created);
      setTasks((prev) => [created, ...prev.filter((t) => t.id !== created.id)]);
      setNotice("Implementation plan and multi-file patch diff generated. Review and approve the patch before isolated execution.");
    } catch (err: any) {
      setError(err.message || "Agent failed to plan task.");
    } finally {
      setBusyAction("");
    }
  };

  const handleReviewPatch = async (decision: "approve" | "reject") => {
    if (!activeTask) return;
    setBusyAction(`review-${decision}`);
    setError("");
    setNotice("");
    try {
      const updated = await api.reviewAgentPatch(activeTask.id, {
        decision,
        reviewer_note: reviewerNote,
        reviewed_by: "senior-developer",
      });
      setActiveTask(updated);
      setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      setNotice(
        decision === "approve"
          ? "Patch cryptographically approved (SHA-256 bound). Ready to apply in isolated workspace & generate regression tests."
          : "Patch rejected. Production repository files remain completely untouched."
      );
    } catch (err: any) {
      setError(err.message || "Failed reviewing patch.");
    } finally {
      setBusyAction("");
    }
  };

  const handleApplyAndGenerateTests = async () => {
    if (!activeTask?.patch_approval?.approval_token) return;
    setBusyAction("apply-tests");
    setError("");
    setNotice("");
    try {
      const updated = await api.applyAgentPatchAndGenerateTests(
        activeTask.id,
        activeTask.patch_approval.approval_token
      );
      setActiveTask(updated);
      setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      setNotice("Approved patch applied in isolated workspace and TestForge regression suite generated. Explicit approval required before executing tests.");
    } catch (err: any) {
      setError(err.message || "Failed applying patch.");
    } finally {
      setBusyAction("");
    }
  };

  const handleApproveAndRunTests = async () => {
    if (!activeTask?.generated_test_info?.test_approval_token) return;
    setBusyAction("run-tests");
    setError("");
    setNotice("");
    try {
      const approved = await api.approveAgentTests(activeTask.id, {
        decision: "approve",
        reviewer_note: "Approved generated regression suite in Agent Mode",
      });
      const executed = await api.executeAgentTests(
        approved.id,
        approved.generated_test_info.test_approval_token
      );
      setActiveTask(executed);
      setTasks((prev) => prev.map((t) => (t.id === executed.id ? executed : t)));
      setNotice(
        `Isolated TestForge run finished: ${executed.test_execution_result?.passed_tests ?? 0}/${
          executed.test_execution_result?.total_tests ?? 0
        } passed.`
      );
    } catch (err: any) {
      setError(err.message || "Failed executing regression tests.");
    } finally {
      setBusyAction("");
    }
  };

  const handlePreparePR = async () => {
    if (!activeTask) return;
    setBusyAction("prepare-pr");
    setError("");
    setNotice("");
    try {
      const updated = await api.prepareAgentPR(activeTask.id, { head_branch: headBranch });
      setActiveTask(updated);
      setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      setNotice(
        `Draft PR Proposal queued in MCP Actions (Approval #${updated.mcp_pr_proposal?.approval_id}). Explicit human approval is required before any external GitHub write.`
      );
    } catch (err: any) {
      setError(err.message || "Failed preparing MCP PR proposal.");
    } finally {
      setBusyAction("");
    }
  };

  const patchStatus = activeTask?.patch_approval?.status || "none";
  const testStatus = activeTask?.generated_test_info?.approval_status || "";

  return (
    <div className="space-y-6">
      {/* Flagship Header & Chat-Style Task Input */}
      <div className="cp-panel cp-grid-fine border-l-2 border-l-[#C7F36B] p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-[4px] border border-[#C7F36B]/40 bg-[#C7F36B]/15">
                <Bot className="h-4 w-4 text-[#C7F36B]" />
              </div>
              <h2 className="font-display text-xl font-bold text-[var(--cp-text)]">CodePilot Agent Mode</h2>
              <span className="rounded-[3px] bg-[#C7F36B] px-2 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-[#101411]">
                SHA-256 Human-Approved
              </span>
            </div>
            <p className="mt-1.5 text-xs text-[var(--cp-text-secondary)]">
              Describe a coding task in natural language for <strong className="font-mono text-[var(--cp-text)]">{repositoryName}</strong>. CodePilot retrieves RAG context, inspects architecture, plans changes, proposes SHA-256 bound diffs, runs isolated TestForge regression suites, and prepares an MCP PR proposal—never modifying production files without explicit approval.
            </p>
          </div>
        </div>

        {/* Demo Quick Prompts */}
        <div className="flex flex-wrap gap-2">
          {DEMO_PROMPTS.map((p) => (
            <button
              key={p}
              onClick={() => handleStartTask(p)}
              disabled={Boolean(busyAction)}
              className="flex items-center gap-1.5 rounded-[4px] border border-[var(--cp-border)] bg-[var(--cp-bg)] px-3 py-1.5 font-mono text-[11px] text-[var(--cp-text-secondary)] transition hover:border-[#C7F36B] hover:text-[var(--cp-text)] disabled:opacity-50"
            >
              <Sparkles className="h-3 w-3 text-[#C7F36B]" />
              {p}
            </button>
          ))}
        </div>

        {/* Task Input Bar */}
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleStartTask()}
            placeholder="Describe a coding task (e.g., 'Fix the identified issue and add regression tests' or 'Add Google authentication to this project')..."
            className="flex-1 rounded-[4px] border border-[var(--cp-border)] bg-[var(--cp-bg)] px-4 py-2.5 font-mono text-xs text-[var(--cp-text)] focus:border-[#C7F36B] focus:outline-none"
          />
          <button
            onClick={() => handleStartTask()}
            disabled={Boolean(busyAction) || !prompt.trim()}
            className="cp-btn-primary flex items-center justify-center gap-2 px-5 py-2.5 text-xs disabled:opacity-50"
          >
            {busyAction === "planning" ? (
              <>
                <RefreshCw className="h-4 w-4 animate-spin" />
                Planning & Generating Patch...
              </>
            ) : (
              <>
                <Send className="h-4 w-4" />
                Launch Agent Task
              </>
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 p-3.5 text-xs text-[#EF4444]">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-[#22C55E]/40 bg-[#22C55E]/10 p-3.5 text-xs text-[#4ADE80]">
          {notice}
        </div>
      )}

      {/* Main Split: Active Agent Workspace + Recent Tasks */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-4">
        {/* Left 3 Columns: Active Task Lifecycle */}
        <div className="space-y-5 lg:col-span-3">
          {!activeTask ? (
            <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-700 bg-[#111827]/60 p-12 text-center">
              <Bot className="h-10 w-10 text-[#6366F1]" />
              <h3 className="mt-3 text-sm font-bold text-white">Ready for Autonomous Engineering</h3>
              <p className="mt-1 max-w-md text-xs text-slate-400">
                Enter any engineering task above or select a quick prompt to run the complete Understand → Plan → Patch → Approve → TestForge → MCP PR pipeline.
              </p>
            </div>
          ) : (
            <>
              {/* Task Status & Progress Steps */}
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Agent Task #{activeTask.id}
                    </div>
                    <h3 className="mt-0.5 text-base font-bold text-white">{activeTask.task_prompt}</h3>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-[#6366F1]/20 px-3 py-1 font-mono text-[11px] font-bold uppercase text-[#06B6D4]">
                      {activeTask.status.replace(/_/g, " ")}
                    </span>
                    <span className="flex items-center gap-1 rounded-full border border-slate-700 bg-[#0B1020] px-2.5 py-1 font-mono text-[10px] text-slate-300">
                      <Lock className="h-3 w-3 text-[#22C55E]" />
                      SHA-256: {(activeTask.patch_hash || "").slice(0, 12)}
                    </span>
                  </div>
                </div>

                {/* Step Progress Log */}
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {(activeTask.steps_log || []).map((st: any, idx: number) => (
                    <div
                      key={idx}
                      className="flex items-start gap-2.5 rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs"
                    >
                      {st.status === "completed" ? (
                        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#22C55E]" />
                      ) : st.status === "rejected" ? (
                        <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#EF4444]" />
                      ) : (
                        <Clock className="mt-0.5 h-4 w-4 shrink-0 text-[#F59E0B]" />
                      )}
                      <div>
                        <div className="font-semibold text-white">
                          Step {st.step}: {st.name}
                        </div>
                        <div className="mt-0.5 text-[11px] text-slate-400">{st.detail}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Context + Implementation Plan + Risks */}
              <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                  <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-300">
                    <Layers className="h-4 w-4 text-[#6366F1]" />
                    Implementation Plan
                  </div>
                  <div className="mt-3 space-y-2.5">
                    {(activeTask.implementation_plan || []).map((step: any, idx: number) => (
                      <div key={idx} className="rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs">
                        <div className="font-bold text-white">
                          {step.step}. {step.title}
                        </div>
                        <p className="mt-1 text-[11px] text-slate-400">{step.detail}</p>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="space-y-4">
                  <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-300">
                      <FileCode className="h-4 w-4 text-[#06B6D4]" />
                      Repository Context & Affected Files
                    </div>
                    <div className="mt-3 space-y-1.5">
                      {(activeTask.affected_files || []).map((af: any, idx: number) => (
                        <div key={idx} className="rounded-lg border border-slate-800 bg-[#0B1020] p-2.5 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-bold text-white">{af.file_path}</span>
                            <span className="rounded bg-[#6366F1]/20 px-1.5 py-0.5 text-[10px] uppercase text-[#6366F1]">
                              {af.action}
                            </span>
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">{af.rationale}</div>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-300">
                      <AlertTriangle className="h-4 w-4 text-[#F59E0B]" />
                      Risks & Pre-Flight Quality Gate
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
                      <span className="rounded-lg border border-slate-700 bg-[#0B1020] px-2.5 py-1 text-slate-300">
                        Security Issues: <strong>{activeTask.pre_flight_checks?.security_findings_count ?? 0}</strong>
                      </span>
                      <span className="rounded-lg border border-slate-700 bg-[#0B1020] px-2.5 py-1 text-slate-300">
                        Bug Alerts: <strong>{activeTask.pre_flight_checks?.bug_detective_findings_count ?? 0}</strong>
                      </span>
                      <span className="rounded-lg border border-slate-700 bg-[#0B1020] px-2.5 py-1 text-slate-300">
                        Review Notes: <strong>{activeTask.pre_flight_checks?.code_review_comments_count ?? 0}</strong>
                      </span>
                    </div>
                    <div className="mt-2.5 space-y-1.5">
                      {(activeTask.risks || []).map((r: any, idx: number) => (
                        <div key={idx} className="text-[11px] text-slate-400">
                          • <strong className="uppercase text-[#F59E0B]">[{r.severity}]</strong> {r.description}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Proposed Code Diff + Human Approval Controls */}
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-bold text-white">
                    <FileDiff className="h-4 w-4 text-[#06B6D4]" />
                    Proposed Multi-File Code Diff
                  </div>
                  <span
                    className={`rounded-full px-3 py-0.5 text-[10px] font-bold uppercase ${
                      patchStatus === "approved" || patchStatus === "applied"
                        ? "bg-[#22C55E]/15 text-[#22C55E]"
                        : patchStatus === "rejected"
                        ? "bg-[#EF4444]/15 text-[#EF4444]"
                        : "bg-[#F59E0B]/15 text-[#F59E0B]"
                    }`}
                  >
                    Approval: {patchStatus}
                  </span>
                </div>

                <DiffHighlighter diff={activeTask.combined_diff} />

                {/* Action Gate 1: Approve / Reject Patch */}
                {patchStatus === "pending" && (
                  <div className="flex flex-wrap items-center gap-3 border-t border-slate-800 pt-4">
                    <input
                      type="text"
                      value={reviewerNote}
                      onChange={(e) => setReviewerNote(e.target.value)}
                      placeholder="Optional reviewer note..."
                      className="flex-1 min-w-[200px] rounded-xl border border-slate-700 bg-[#0B1020] px-3 py-2 text-xs text-white"
                    />
                    <button
                      onClick={() => handleReviewPatch("approve")}
                      disabled={Boolean(busyAction)}
                      className="flex items-center gap-1.5 rounded-xl bg-[#22C55E] px-4 py-2 text-xs font-bold text-slate-950 hover:bg-[#16A34A] disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      Approve Patch (SHA-256 Bound)
                    </button>
                    <button
                      onClick={() => handleReviewPatch("reject")}
                      disabled={Boolean(busyAction)}
                      className="flex items-center gap-1.5 rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 px-4 py-2 text-xs font-bold text-[#EF4444] hover:bg-[#EF4444]/20 disabled:opacity-50"
                    >
                      <XCircle className="h-4 w-4" />
                      Reject Patch
                    </button>
                  </div>
                )}

                {/* Action Gate 2: Apply Approved Patch in Isolated Workspace & Generate Regression Tests */}
                {patchStatus === "approved" && (
                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4">
                    <div className="text-xs text-[#4ADE80]">
                      Patch approved! Apply inside an isolated workspace (production untouched) and generate TestForge regression tests.
                    </div>
                    <button
                      onClick={handleApplyAndGenerateTests}
                      disabled={Boolean(busyAction)}
                      className="flex items-center gap-2 rounded-xl bg-[#6366F1] px-5 py-2.5 text-xs font-bold text-white hover:bg-[#5558E6] disabled:opacity-50"
                    >
                      <FlaskConical className="h-4 w-4" />
                      {busyAction === "apply-tests"
                        ? "Applying & Generating Tests..."
                        : "Apply in Sandbox & Generate Tests"}
                    </button>
                  </div>
                )}
              </div>

              {/* TestForge Regression Tests & Execution Output */}
              {activeTask.generated_test_info?.generated_test_code && (
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-sm font-bold text-white">
                      <FlaskConical className="h-4 w-4 text-[#22C55E]" />
                      TestForge Regression Suite ({activeTask.generated_test_info.framework})
                    </div>
                    <span className="rounded-full bg-slate-800 px-2.5 py-0.5 font-mono text-[10px] uppercase text-[#06B6D4]">
                      Test Status: {testStatus}
                    </span>
                  </div>

                  <pre className="max-h-60 overflow-auto rounded-xl border border-slate-800 bg-[#060913] p-3 font-mono text-[11px] text-slate-200">
                    {activeTask.generated_test_info.generated_test_code}
                  </pre>

                  {testStatus === "pending" && (
                    <div className="flex items-center justify-between gap-3 border-t border-slate-800 pt-3">
                      <span className="text-xs text-[#F59E0B]">
                        Human approval is required before executing generated tests in the isolated sandbox.
                      </span>
                      <button
                        onClick={handleApproveAndRunTests}
                        disabled={Boolean(busyAction)}
                        className="flex items-center gap-2 rounded-xl bg-[#22C55E] px-5 py-2.5 text-xs font-bold text-slate-950 hover:bg-[#16A34A] disabled:opacity-50"
                      >
                        <Play className="h-4 w-4" />
                        {busyAction === "run-tests"
                          ? "Executing in Sandbox..."
                          : "Approve & Execute Tests"}
                      </button>
                    </div>
                  )}

                  {activeTask.test_execution_result?.execution_id && (
                    <div className="rounded-xl border border-slate-800 bg-[#0B1020] p-4 space-y-2 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-bold text-white">
                          Isolated Test Execution #{activeTask.test_execution_result.execution_id}
                        </span>
                        <span
                          className={`rounded-full px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase ${
                            activeTask.test_execution_result.execution_status === "passed"
                              ? "bg-[#22C55E]/15 text-[#22C55E]"
                              : "bg-[#EF4444]/15 text-[#EF4444]"
                          }`}
                        >
                          {activeTask.test_execution_result.execution_status} •{" "}
                          {activeTask.test_execution_result.passed_tests}/
                          {activeTask.test_execution_result.total_tests} passed (
                          {activeTask.test_execution_result.duration_ms}ms)
                        </span>
                      </div>
                      {activeTask.test_execution_result.stdout && (
                        <pre className="max-h-40 overflow-auto rounded bg-slate-950 p-2.5 font-mono text-[10px] text-slate-300">
                          {activeTask.test_execution_result.stdout}
                        </pre>
                      )}
                      {activeTask.test_execution_result.failure_analysis && (
                        <div className="rounded border border-[#F59E0B]/30 bg-[#F59E0B]/10 p-2.5 text-[11px] text-[#F59E0B]">
                          Diagnosis: {activeTask.test_execution_result.failure_analysis}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* Final Summary & MCP Pull Request Proposal */}
              {(patchStatus === "approved" || patchStatus === "applied") && (
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
                  <div className="flex items-center gap-2 text-sm font-bold text-white">
                    <GitPullRequest className="h-4 w-4 text-[#6366F1]" />
                    Final Task Report & MCP Pull Request Proposal
                  </div>
                  {activeTask.final_summary && (
                    <p className="text-xs leading-relaxed text-slate-300">{activeTask.final_summary}</p>
                  )}

                  {activeTask.mcp_pr_proposal?.approval_id ? (
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#22C55E]/30 bg-[#22C55E]/10 p-3.5 text-xs">
                      <div className="text-[#4ADE80]">
                        <ShieldCheck className="mr-1.5 inline h-4 w-4" />
                        MCP Pull Request Proposal #{activeTask.mcp_pr_proposal.approval_id} queued (Status:{" "}
                        <strong>{activeTask.mcp_pr_proposal.approval_status}</strong>). Never pushed or merged automatically.
                      </div>
                      {onNavigateToMcp && (
                        <button
                          onClick={onNavigateToMcp}
                          className="rounded-lg bg-[#6366F1] px-3.5 py-1.5 font-semibold text-white hover:bg-[#5558E6]"
                        >
                          Open MCP Approval Queue →
                        </button>
                      )}
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-3">
                      <input
                        type="text"
                        value={headBranch}
                        onChange={(e) => setHeadBranch(e.target.value)}
                        className="rounded-xl border border-slate-700 bg-[#0B1020] px-3 py-2 font-mono text-xs text-white"
                      />
                      <button
                        onClick={handlePreparePR}
                        disabled={Boolean(busyAction)}
                        className="flex items-center gap-2 rounded-xl bg-[#6366F1] px-5 py-2.5 text-xs font-bold text-white hover:bg-[#5558E6] disabled:opacity-50"
                      >
                        <GitPullRequest className="h-4 w-4" />
                        {busyAction === "prepare-pr"
                          ? "Creating MCP Proposal..."
                          : "Prepare MCP PR Proposal (Human-Gated)"}
                      </button>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>

        {/* Right Column: Agent Task History */}
        <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 h-fit space-y-3">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
            Agent Tasks ({tasks.length})
          </div>
          {tasks.length === 0 ? (
            <p className="text-xs text-slate-500">No agent tasks run for this repository yet.</p>
          ) : (
            <div className="space-y-2">
              {tasks.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setActiveTask(t)}
                  className={`w-full rounded-xl border p-3 text-left text-xs transition ${
                    activeTask?.id === t.id
                      ? "border-[#6366F1] bg-[#6366F1]/10"
                      : "border-slate-800 bg-[#0B1020] hover:border-slate-700"
                  }`}
                >
                  <div className="line-clamp-2 font-semibold text-white">{t.task_prompt}</div>
                  <div className="mt-1.5 flex items-center justify-between text-[10px] text-slate-400">
                    <span className="uppercase text-[#06B6D4]">{t.status.replace(/_/g, " ")}</span>
                    <span>#{t.id}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
