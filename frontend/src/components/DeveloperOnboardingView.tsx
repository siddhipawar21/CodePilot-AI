"use client";

import React, { useEffect, useState } from "react";
import {
  GraduationCap,
  RefreshCw,
  CheckCircle2,
  Circle,
  FileCode,
  Folder,
  KeyRound,
  Database,
  Globe,
  Terminal,
  Rocket,
  Shield,
  MessageSquareCode,
  Send,
  Compass,
} from "lucide-react";
import { api, FolderTreeNode } from "@/lib/api";

interface DeveloperOnboardingViewProps {
  repositoryId: number;
  repositoryName: string;
  folderTree?: FolderTreeNode[];
  onInspectFile: (filePath: string, startLine?: number, endLine?: number) => void;
}

const LEARNING_PATHS = [
  "Beginner Developer",
  "Frontend Developer",
  "Backend Developer",
  "AI/ML Developer",
  "Full-Stack Developer",
];

function MiniFolderTree({
  nodes,
  onSelectFile,
  depth = 0,
}: {
  nodes: FolderTreeNode[];
  onSelectFile: (path: string) => void;
  depth?: number;
}) {
  return (
    <div className={depth > 0 ? "ml-3 border-l border-slate-800 pl-2" : ""}>
      {nodes.map((node) => (
        <div key={node.path} className="my-0.5">
          {node.type === "directory" ? (
            <div>
              <div className="flex items-center gap-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-300">
                <Folder className="h-3 w-3 text-[#F59E0B]" />
                <span>{node.name}/</span>
              </div>
              {node.children && (
                <MiniFolderTree nodes={node.children} onSelectFile={onSelectFile} depth={depth + 1} />
              )}
            </div>
          ) : (
            <button
              onClick={() => onSelectFile(node.path)}
              className="flex items-center gap-1.5 py-0.5 font-mono text-[11px] text-slate-400 hover:text-[#06B6D4]"
            >
              <FileCode className="h-3 w-3 text-[#6366F1]" />
              <span>{node.name}</span>
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

export default function DeveloperOnboardingView({
  repositoryId,
  repositoryName,
  folderTree = [],
  onInspectFile,
}: DeveloperOnboardingViewProps) {
  const [learningPath, setLearningPath] = useState("Full-Stack Developer");
  const [experienceLevel, setExperienceLevel] = useState("Intermediate");
  const [guide, setGuide] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [checkedSteps, setCheckedSteps] = useState<Record<number, boolean>>({});
  const [activeSection, setActiveSection] = useState<
    "overview" | "setup" | "architecture" | "tasks" | "assistant"
  >("overview");

  // Onboarding Q&A state
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [qaHistory, setQaHistory] = useState<Array<{ q: string; answer: string; citations: any[] }>>([]);

  const generateGuide = async (pathOverride?: string) => {
    if (!repositoryId) return;
    const chosen = pathOverride || learningPath;
    setLoading(true);
    setError("");
    try {
      const res = await api.generateOnboardingGuideV2({
        repository_id: repositoryId,
        learning_path: chosen,
        experience_level: experienceLevel,
        area_of_interest: chosen,
      });
      setGuide(res);
    } catch (err: any) {
      setError(err.message || "Failed generating onboarding guide.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!repositoryId) return;
    api
      .listOnboardingGuides(repositoryId)
      .then((res) => {
        if (res.guides && res.guides.length > 0 && res.guides[0].installation_instructions?.length > 0) {
          setGuide(res.guides[0]);
        } else {
          generateGuide();
        }
      })
      .catch(() => generateGuide());
  }, [repositoryId]);

  const handleAsk = async () => {
    if (!question.trim() || !repositoryId) return;
    const q = question.trim();
    setAsking(true);
    try {
      const res = await api.askOnboardingQuestion(repositoryId, q);
      setQaHistory((prev) => [{ q, answer: res.answer, citations: res.citations || [] }, ...prev]);
      setQuestion("");
    } catch (err: any) {
      setQaHistory((prev) => [{ q, answer: `Error: ${err.message}`, citations: [] }, ...prev]);
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Learning Path Selector */}
      <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <GraduationCap className="h-5 w-5 text-[#22C55E]" />
              <h2 className="text-lg font-bold text-white">Developer Onboarding Intelligence</h2>
              <span className="rounded-full bg-[#22C55E]/15 px-2.5 py-0.5 font-mono text-xs text-[#22C55E]">
                {repositoryName}
              </span>
            </div>
            <p className="mt-1 text-xs text-[#94A3B8]">
              Personalized, source-grounded onboarding strictly extracted from repository files — zero invented commands and zero exposed secrets.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={experienceLevel}
              onChange={(e) => setExperienceLevel(e.target.value)}
              className="rounded-xl border border-slate-700 bg-[#0B1020] px-3 py-2 text-xs text-white"
            >
              <option value="Beginner">Beginner</option>
              <option value="Intermediate">Intermediate</option>
              <option value="Senior">Senior</option>
            </select>

            <button
              onClick={() => generateGuide()}
              disabled={loading}
              className="flex items-center gap-2 rounded-xl bg-[#6366F1] px-4 py-2 text-xs font-bold text-white hover:bg-[#5558E6] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              {loading ? "Building Guide..." : "Generate Guide"}
            </button>
          </div>
        </div>

        {/* 5 Guided Learning Paths */}
        <div className="flex flex-wrap gap-2">
          {LEARNING_PATHS.map((lp) => (
            <button
              key={lp}
              onClick={() => {
                setLearningPath(lp);
                generateGuide(lp);
              }}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                learningPath === lp
                  ? "bg-[#22C55E] text-slate-950 shadow"
                  : "border border-slate-700 bg-[#0B1020] text-slate-300 hover:border-[#22C55E]"
              }`}
            >
              {lp}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 p-3 text-xs text-[#EF4444]">
          {error}
        </div>
      )}

      {/* Section Tabs */}
      <div className="flex flex-wrap gap-1.5 rounded-2xl border border-slate-800 bg-[#111827] p-2 text-xs">
        {[
          { id: "overview", label: "Overview & File Explorer", icon: Compass },
          { id: "setup", label: "Setup Checklist & Env Vars", icon: Terminal },
          { id: "architecture", label: "API, DB, Auth & Deploy", icon: Database },
          { id: "tasks", label: "Learning Path & First Tasks", icon: Rocket },
          { id: "assistant", label: "Ask CodePilot Assistant", icon: MessageSquareCode },
        ].map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveSection(tab.id as any)}
              className={`flex items-center gap-1.5 rounded-xl px-3.5 py-2 font-semibold transition ${
                activeSection === tab.id
                  ? "bg-[#6366F1] text-white"
                  : "text-slate-400 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {guide && (
        <>
          {/* SECTION 1: OVERVIEW + INTERACTIVE FILE EXPLORER */}
          {activeSection === "overview" && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="space-y-5 lg:col-span-2">
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                  <h3 className="text-sm font-bold text-white">1. Project Overview & Tech Stack</h3>
                  <p className="mt-2 text-xs leading-relaxed text-slate-300">{guide.overview}</p>
                  <div className="mt-4 flex flex-wrap gap-2">
                    {(guide.technology_stack?.frameworks || []).map((fw: string) => (
                      <span key={fw} className="rounded-lg bg-[#6366F1]/15 px-2.5 py-1 text-xs font-semibold text-[#6366F1]">
                        {fw}
                      </span>
                    ))}
                    {Object.entries(guide.technology_stack?.languages || {}).map(([lang, pct]: any) => (
                      <span key={lang} className="rounded-lg border border-slate-700 bg-[#0B1020] px-2.5 py-1 font-mono text-xs text-[#06B6D4]">
                        {lang}: {pct}%
                      </span>
                    ))}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                  <h3 className="text-sm font-bold text-white">2. Application Entry Points & Important Files</h3>
                  <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {(guide.important_files || []).map((item: any, idx: number) => (
                      <button
                        key={idx}
                        onClick={() => onInspectFile(item.file_path, item.start_line, item.end_line)}
                        className="rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-left transition hover:border-[#06B6D4]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate font-mono text-xs font-semibold text-white">
                            {item.file_path}
                          </span>
                          <span className="rounded bg-[#6366F1]/15 px-1.5 py-0.5 text-[10px] uppercase text-[#6366F1]">
                            {item.module_role}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-slate-400">{item.reason}</p>
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Interactive File Explorer */}
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <h3 className="text-sm font-bold text-white">Interactive File Explorer</h3>
                <p className="mt-1 text-[11px] text-slate-400">
                  Click any file to inspect its verified source code.
                </p>
                <div className="mt-3 max-h-[460px] overflow-y-auto rounded-xl border border-slate-800 bg-[#0B1020] p-3">
                  {folderTree.length > 0 ? (
                    <MiniFolderTree nodes={folderTree} onSelectFile={(fp) => onInspectFile(fp)} />
                  ) : (
                    <div className="space-y-1">
                      {(guide.important_files || []).map((f: any) => (
                        <button
                          key={f.file_path}
                          onClick={() => onInspectFile(f.file_path)}
                          className="block w-full truncate text-left font-mono text-xs text-slate-300 hover:text-[#06B6D4]"
                        >
                          {f.file_path}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* SECTION 2: SETUP CHECKLIST & ENVIRONMENT VARIABLES */}
          {activeSection === "setup" && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <h3 className="text-sm font-bold text-white">Interactive Setup Checklist</h3>
                <p className="mt-1 text-xs text-slate-400">
                  Commands extracted strictly from actual manifests (`requirements.txt`, `package.json`, `pyproject.toml`, `.env.example`).
                </p>
                <div className="mt-4 space-y-2.5">
                  {(guide.installation_instructions || []).map((step: any) => {
                    const checked = Boolean(checkedSteps[step.step]);
                    return (
                      <div
                        key={step.step}
                        onClick={() =>
                          setCheckedSteps((prev) => ({ ...prev, [step.step]: !prev[step.step] }))
                        }
                        className={`cursor-pointer rounded-xl border p-3.5 transition ${
                          checked
                            ? "border-[#22C55E]/50 bg-[#22C55E]/10"
                            : "border-slate-800 bg-[#0B1020] hover:border-slate-700"
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          {checked ? (
                            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#22C55E]" />
                          ) : (
                            <Circle className="h-4 w-4 shrink-0 text-slate-500" />
                          )}
                          <span className="text-xs font-bold text-white">
                            {step.step}. {step.title}
                          </span>
                        </div>
                        <div className="mt-2 rounded bg-slate-950 px-3 py-1.5 font-mono text-[11px] text-[#06B6D4]">
                          {step.command}
                        </div>
                        <div className="mt-1 text-[10px] text-slate-500">
                          Source: {step.source_file}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <div className="flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-[#F59E0B]" />
                  <h3 className="text-sm font-bold text-white">Environment Variables (Names Only)</h3>
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  Variable names discovered in `.env.example` or `os.getenv` / `process.env`. Secret values are never displayed.
                </p>
                <div className="mt-4 max-h-[420px] space-y-2 overflow-y-auto">
                  {(guide.environment_variables || []).length === 0 ? (
                    <p className="text-xs text-slate-400">No environment variables detected in indexed files.</p>
                  ) : (
                    guide.environment_variables.map((env: any, idx: number) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs"
                      >
                        <div>
                          <div className="font-mono font-bold text-[#F59E0B]">{env.name}</div>
                          <div className="text-[11px] text-slate-400">{env.note}</div>
                        </div>
                        <button
                          onClick={() => onInspectFile(env.source_file, env.line_number, env.line_number + 10)}
                          className="font-mono text-[10px] text-[#06B6D4] hover:underline"
                        >
                          {env.source_file}:{env.line_number}
                        </button>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}

          {/* SECTION 3: ARCHITECTURE, API, DB, AUTH, TESTING & DEPLOYMENT */}
          {activeSection === "architecture" && (
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <div className="flex items-center gap-2 text-sm font-bold text-white">
                  <Globe className="h-4 w-4 text-[#6366F1]" />
                  API Documentation ({guide.api_documentation?.length || 0} routes)
                </div>
                <div className="mt-3 max-h-60 space-y-1.5 overflow-y-auto">
                  {(guide.api_documentation || []).map((ep: any, idx: number) => (
                    <button
                      key={idx}
                      onClick={() => onInspectFile(ep.file_path, ep.line_number, ep.line_number + 20)}
                      className="flex w-full items-center justify-between rounded-lg border border-slate-800 bg-[#0B1020] px-3 py-2 text-left font-mono text-[11px] hover:border-[#6366F1]"
                    >
                      <span>
                        <strong className="text-[#06B6D4]">{ep.method}</strong> {ep.path}
                      </span>
                      <span className="text-slate-400">{ep.handler}()</span>
                    </button>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <div className="flex items-center gap-2 text-sm font-bold text-white">
                  <Shield className="h-4 w-4 text-[#22C55E]" />
                  Authentication & Security Flow
                </div>
                <p className="mt-2 text-xs text-slate-300">{guide.authentication_flow?.summary}</p>
                <div className="mt-3 space-y-1.5">
                  {(guide.authentication_flow?.files || []).map((f: any, idx: number) => (
                    <button
                      key={idx}
                      onClick={() => onInspectFile(f.file_path, 1, 60)}
                      className="flex w-full items-center justify-between rounded-lg border border-slate-800 bg-[#0B1020] px-3 py-2 font-mono text-[11px] text-[#06B6D4] hover:border-[#22C55E]"
                    >
                      <span>{f.file_path}</span>
                      <span className="text-slate-400">{f.role}</span>
                    </button>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <div className="flex items-center gap-2 text-sm font-bold text-white">
                  <Terminal className="h-4 w-4 text-[#06B6D4]" />
                  Testing Instructions
                </div>
                <div className="mt-3 space-y-2">
                  {(guide.testing_instructions || []).map((t: any, idx: number) => (
                    <div key={idx} className="rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs">
                      <div className="font-bold text-white">{t.framework}</div>
                      <div className="mt-1 font-mono text-[11px] text-[#22C55E]">{t.command}</div>
                      <div className="mt-1 text-[11px] text-slate-400">{t.evidence}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <div className="flex items-center gap-2 text-sm font-bold text-white">
                  <Rocket className="h-4 w-4 text-[#F59E0B]" />
                  Deployment Instructions
                </div>
                <div className="mt-3 space-y-2">
                  {(guide.deployment_instructions || []).map((d: any, idx: number) => (
                    <div key={idx} className="rounded-xl border border-slate-800 bg-[#0B1020] p-3 text-xs">
                      <div className="font-bold text-white">{d.method}</div>
                      <div className="mt-1 font-mono text-[11px] text-[#F59E0B]">{d.command}</div>
                      <div className="mt-1 text-[11px] text-slate-400">{d.detail}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* SECTION 4: LEARNING PATH & FIRST TASKS */}
          {activeSection === "tasks" && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <h3 className="text-sm font-bold text-white">Guided Learning Sequence ({guide.learning_path})</h3>
                <div className="mt-4 space-y-3">
                  {(guide.learning_sequence || []).map((seq: any, idx: number) => (
                    <div key={idx} className="rounded-xl border border-slate-800 bg-[#0B1020] p-4 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-white">{seq.phase}</span>
                        <span className="rounded bg-[#6366F1]/20 px-2 py-0.5 text-[10px] font-semibold text-[#6366F1]">
                          {seq.duration}
                        </span>
                      </div>
                      <p className="mt-2 text-slate-300">{seq.focus}</p>
                      <p className="mt-1 text-[11px] text-slate-400">{seq.level_note}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                <h3 className="text-sm font-bold text-white">Recommended First Tasks</h3>
                <div className="mt-4 space-y-3">
                  {(guide.starter_tasks || []).map((task: any) => (
                    <div key={task.id} className="rounded-xl border border-slate-800 bg-[#0B1020] p-4 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-white">{task.title}</span>
                        <span className="rounded-full bg-[#22C55E]/15 px-2.5 py-0.5 text-[10px] font-bold text-[#22C55E]">
                          {task.difficulty}
                        </span>
                      </div>
                      <p className="mt-2 text-slate-300">{task.description}</p>
                      <button
                        onClick={() => onInspectFile(task.target_file, 1, 60)}
                        className="mt-2 inline-flex items-center gap-1 font-mono text-[11px] text-[#06B6D4] hover:underline"
                      >
                        <FileCode className="h-3.5 w-3.5" />
                        Open {task.target_file} (Lines {task.lines})
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* SECTION 5: ASK CODEPILOT ONBOARDING ASSISTANT */}
          {activeSection === "assistant" && (
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5 space-y-4">
              <div>
                <h3 className="text-sm font-bold text-white">Ask CodePilot Onboarding Assistant</h3>
                <p className="mt-1 text-xs text-slate-400">
                  Ask questions while reading the onboarding guide — every answer is verified against indexed source files.
                </p>
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleAsk()}
                  placeholder="e.g., How do I add a new API route? Where are database models defined?"
                  className="flex-1 rounded-xl border border-slate-800 bg-[#0B1020] px-4 py-2.5 text-xs text-white focus:border-[#6366F1] focus:outline-none"
                />
                <button
                  onClick={handleAsk}
                  disabled={asking || !question.trim()}
                  className="flex items-center gap-2 rounded-xl bg-[#6366F1] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[#5558E6] disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" />
                  {asking ? "Thinking..." : "Ask"}
                </button>
              </div>

              <div className="space-y-3">
                {qaHistory.map((item, idx) => (
                  <div key={idx} className="rounded-xl border border-slate-800 bg-[#0B1020] p-4 space-y-2">
                    <div className="text-xs font-bold text-[#06B6D4]">Q: {item.q}</div>
                    <div className="whitespace-pre-wrap text-xs text-slate-200">{item.answer}</div>
                    {item.citations.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-2 border-t border-slate-800">
                        {item.citations.map((c: any, ci: number) => (
                          <button
                            key={ci}
                            onClick={() => onInspectFile(c.file_path, c.start_line, c.end_line)}
                            className="rounded border border-slate-700 bg-[#111827] px-2 py-0.5 font-mono text-[10px] text-[#06B6D4] hover:border-[#06B6D4]"
                          >
                            {c.file_path}:{c.start_line}–{c.end_line}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
