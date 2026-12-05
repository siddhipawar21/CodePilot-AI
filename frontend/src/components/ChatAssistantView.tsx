"use client";

import React, { useState, useEffect, useCallback } from "react";
import {
  Send,
  Sparkles,
  FileCode,
  CheckCircle2,
  AlertTriangle,
  Copy,
  Check,
  BarChart3,
  Play,
  RefreshCw,
  Clock,
  ShieldCheck,
  Search,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { api, CitationItem } from "@/lib/api";

interface ChatAssistantViewProps {
  repositoryId: number;
  repositoryName: string;
  onInspectCitation: (filePath: string, startLine: number, endLine: number) => void;
}

const EXAMPLE_QUESTIONS = [
  "Explain this project architecture.",
  "How does authentication and security validation work?",
  "Where are API endpoints defined?",
  "Explain the database connection and SQLAlchemy models.",
  "How does the Qdrant RAG hybrid retrieval pipeline work?",
  "Which files should I understand first?",
  "How does human approval work for MCP GitHub write actions?",
];

export default function ChatAssistantView({
  repositoryId,
  repositoryName,
  onInspectCitation,
}: ChatAssistantViewProps) {
  const [activeSubTab, setActiveSubTab] = useState<"chat" | "evaluation">("chat");
  const [question, setQuestion] = useState("");
  const [fileFilter, setFileFilter] = useState("");
  const [asking, setAsking] = useState(false);
  const [messages, setMessages] = useState<any[]>([]);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  // Evaluation state
  const [evalData, setEvalData] = useState<any>(null);
  const [runningEval, setRunningEval] = useState(false);

  useEffect(() => {
    if (!repositoryId) return;
    // Load conversation history
    api
      .getConversations(repositoryId)
      .then((res) => {
        if (res.conversations && res.conversations.length > 0) {
          setMessages(res.conversations[0].messages || []);
        } else {
          setMessages([]);
        }
      })
      .catch(() => {});
  }, [repositoryId]);

  const handleAsk = async (qText?: string) => {
    const queryToUse = (qText ?? question).trim();
    if (!queryToUse || !repositoryId) return;
    setAsking(true);
    if (!qText) setQuestion("");

    const optimisticUserMsg = {
      id: Date.now(),
      role: "user",
      content: queryToUse,
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);

    try {
      const res = await api.askQuestion({
        repository_id: repositoryId,
        question: queryToUse,
        file_path_filter: fileFilter.trim() || undefined,
      });

      const assistantMsg = {
        id: res.message_id || Date.now() + 1,
        role: "assistant",
        content: res.answer,
        verification_status: res.verification_status,
        confidence_score: res.confidence_score,
        latency_ms: res.latency_ms,
        agent_trace: res.agent_trace || [],
        citations: res.citations || [],
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now() + 2,
          role: "assistant",
          content: `Error retrieving grounded response: ${err.message}`,
          verification_status: "error",
          citations: [],
        },
      ]);
    } finally {
      setAsking(false);
    }
  };

  const handleRunEvaluation = useCallback(async () => {
    if (!repositoryId) return;
    setRunningEval(true);
    try {
      const data = await api.runEvaluation(repositoryId);
      setEvalData(data);
    } catch (err) {
      console.error("Evaluation failed:", err);
    } finally {
      setRunningEval(false);
    }
  }, [repositoryId]);

  useEffect(() => {
    if (activeSubTab === "evaluation" && repositoryId && !evalData) {
      handleRunEvaluation();
    }
  }, [activeSubTab, repositoryId, evalData, handleRunEvaluation]);

  const evalChartData = evalData?.summary_metrics
    ? [
        { name: "Precision", score: evalData.summary_metrics.retrieval_precision },
        { name: "Recall", score: evalData.summary_metrics.retrieval_recall },
        { name: "Citation Acc.", score: evalData.summary_metrics.citation_accuracy },
        { name: "Faithfulness", score: evalData.summary_metrics.answer_faithfulness },
      ]
    : [];

  return (
    <div className="space-y-6">
      {/* Mode Switcher Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-[#111827] p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#6366F1]/15 text-[#6366F1]">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-white">
              AI Code Assistant & RAG Retrieval Engine
            </h2>
            <p className="text-xs text-[#94A3B8]">
              Active Repository:{" "}
              <span className="font-mono font-semibold text-[#06B6D4]">
                {repositoryName}
              </span>{" "}
              • Strict repository-isolated Qdrant retrieval with verified line citations
            </p>
          </div>
        </div>

        <div className="flex rounded-xl border border-slate-800 bg-[#0B1020] p-1 text-xs">
          <button
            onClick={() => setActiveSubTab("chat")}
            className={`flex items-center gap-1.5 rounded-lg px-4 py-2 font-semibold transition ${
              activeSubTab === "chat"
                ? "bg-[#6366F1] text-white"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Grounded Code Chat
          </button>
          <button
            onClick={() => setActiveSubTab("evaluation")}
            className={`flex items-center gap-1.5 rounded-lg px-4 py-2 font-semibold transition ${
              activeSubTab === "evaluation"
                ? "bg-[#06B6D4] text-slate-950"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <BarChart3 className="h-3.5 w-3.5" />
            Retrieval Evaluation Suite
          </button>
        </div>
      </div>

      {activeSubTab === "chat" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-4">
          {/* Left 3 cols: Chat Workspace */}
          <div className="flex h-[650px] flex-col rounded-2xl border border-slate-800 bg-[#111827] lg:col-span-3">
            {/* Messages Scroll Area */}
            <div className="flex-1 space-y-5 overflow-y-auto p-6">
              {messages.length === 0 ? (
                <div className="flex h-full flex-col items-center justify-center text-center">
                  <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#6366F1]/15 text-[#6366F1]">
                    <Sparkles className="h-7 w-7" />
                  </div>
                  <h3 className="text-lg font-bold text-white">
                    Ask Anything About `{repositoryName}`
                  </h3>
                  <p className="mt-1 max-w-md text-xs text-[#94A3B8]">
                    Every factual claim is backed by clickable file paths and verified line numbers. If information is not in the repository, CodePilot AI explicitly tells you.
                  </p>
                  <div className="mt-6 flex max-w-2xl flex-wrap justify-center gap-2">
                    {EXAMPLE_QUESTIONS.map((eq) => (
                      <button
                        key={eq}
                        onClick={() => handleAsk(eq)}
                        className="rounded-xl border border-slate-800 bg-[#0B1020] px-3.5 py-2 text-left text-xs text-slate-300 transition hover:border-[#6366F1] hover:text-white"
                      >
                        {eq}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                messages.map((msg, idx) => (
                  <div
                    key={msg.id || idx}
                    className={`flex flex-col ${
                      msg.role === "user" ? "items-end" : "items-start"
                    }`}
                  >
                    <div
                      className={`max-w-3xl rounded-2xl p-5 ${
                        msg.role === "user"
                          ? "bg-[#6366F1] text-white"
                          : "border border-slate-800 bg-[#0B1020] text-slate-200"
                      }`}
                    >
                      {msg.role === "assistant" && (
                        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5 text-xs">
                          <div className="flex items-center gap-2">
                            {msg.verification_status === "verified" ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-[#22C55E]/15 px-2.5 py-0.5 font-medium text-[#22C55E]">
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Source-Verified Grounded Answer
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 rounded-full bg-[#F59E0B]/15 px-2.5 py-0.5 font-medium text-[#F59E0B]">
                                <AlertTriangle className="h-3.5 w-3.5" />
                                Abstained / Insufficient Repo Evidence
                              </span>
                            )}
                            {msg.confidence_score !== undefined && (
                              <span className="font-mono text-[11px] text-slate-400">
                                Confidence: {Math.round(msg.confidence_score * 100)}%
                              </span>
                            )}
                            {msg.latency_ms !== undefined && (
                              <span className="font-mono text-[11px] text-slate-500">
                                • {msg.latency_ms}ms
                              </span>
                            )}
                          </div>

                          <button
                            onClick={() => {
                              navigator.clipboard.writeText(msg.content);
                              setCopiedIdx(idx);
                              setTimeout(() => setCopiedIdx(null), 1500);
                            }}
                            className="flex items-center gap-1 rounded border border-slate-800 bg-[#111827] px-2 py-1 text-[11px] text-slate-300 hover:text-white"
                          >
                            {copiedIdx === idx ? (
                              <>
                                <Check className="h-3 w-3 text-[#22C55E]" />
                                Copied
                              </>
                            ) : (
                              <>
                                <Copy className="h-3 w-3" />
                                Copy Response
                              </>
                            )}
                          </button>
                        </div>
                      )}

                      {/* Content */}
                      <div className="whitespace-pre-wrap font-sans text-xs leading-relaxed sm:text-sm">
                        {msg.content}
                      </div>

                      {/* Clickable Verified Citations */}
                      {msg.citations && msg.citations.length > 0 && (
                        <div className="mt-4 border-t border-slate-800/80 pt-3">
                          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[#06B6D4]">
                            Verified Source Citations (Click to Inspect Exact Lines)
                          </div>
                          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                            {msg.citations.map((cit: CitationItem, cIdx: number) => (
                              <button
                                key={cIdx}
                                onClick={() =>
                                  onInspectCitation(
                                    cit.file_path,
                                    cit.start_line,
                                    cit.end_line
                                  )
                                }
                                className="flex flex-col items-start rounded-xl border border-slate-800 bg-[#111827] p-3 text-left transition hover:border-[#06B6D4]"
                              >
                                <div className="flex w-full items-center justify-between gap-2">
                                  <span className="truncate font-mono text-xs font-semibold text-white">
                                    {cit.file_path}
                                  </span>
                                  <span className="shrink-0 rounded bg-[#22C55E]/15 px-2 py-0.5 font-mono text-[10px] font-bold text-[#22C55E]">
                                    Lines: {cit.start_line}–{cit.end_line}
                                  </span>
                                </div>
                                <div className="mt-1 font-mono text-[11px] text-[#94A3B8]">
                                  Symbol: <span className="text-slate-200">{cit.symbol_name}</span> ({cit.symbol_type})
                                </div>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}

              {asking && (
                <div className="flex items-center gap-2 text-xs text-[#06B6D4]">
                  <RefreshCw className="h-4 w-4 animate-spin" />
                  Querying Qdrant vectors, reranking AST symbols, and verifying line-level citations...
                </div>
              )}
            </div>

            {/* Input Footer */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleAsk();
              }}
              className="border-t border-slate-800 bg-[#0B1020] p-4"
            >
              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  type="text"
                  value={fileFilter}
                  onChange={(e) => setFileFilter(e.target.value)}
                  placeholder="Optional file filter (e.g. security.py)"
                  className="w-full rounded-xl border border-slate-800 bg-[#111827] px-3 py-2.5 font-mono text-xs text-slate-200 placeholder-slate-500 focus:border-[#6366F1] focus:outline-none sm:w-56"
                />
                <div className="relative flex-1">
                  <input
                    type="text"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask a technical question about the repository..."
                    className="w-full rounded-xl border border-slate-800 bg-[#111827] py-2.5 pl-4 pr-12 text-sm text-white placeholder-slate-500 focus:border-[#6366F1] focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={asking || !question.trim()}
                    className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg bg-[#6366F1] p-2 text-white hover:bg-[#5558E6] disabled:opacity-50"
                  >
                    <Send className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </form>
          </div>

          {/* Right Col: Prompt Presets & Grounding Policy */}
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Suggested Engineering Queries
              </h3>
              <div className="mt-3 space-y-2">
                {EXAMPLE_QUESTIONS.map((eq) => (
                  <button
                    key={eq}
                    onClick={() => handleAsk(eq)}
                    disabled={asking}
                    className="w-full rounded-xl border border-slate-800 bg-[#0B1020] p-2.5 text-left text-xs text-slate-300 transition hover:border-[#6366F1] hover:text-white"
                  >
                    {eq}
                  </button>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-[#22C55E]/30 bg-[#111827] p-5">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#22C55E]">
                <ShieldCheck className="h-4 w-4" />
                Zero-Hallucination Citation Policy
              </div>
              <p className="mt-2 text-xs leading-relaxed text-[#94A3B8]">
                Every citation is cross-checked against SQL `RepositoryFile` line counts before rendering. Try asking about an unimplemented topic (e.g.,{" "}
                <button
                  onClick={() =>
                    handleAsk("Where is the Solidity blockchain smart contract deployed?")
                  }
                  className="font-mono text-[#06B6D4] underline"
                >
                  Solidity smart contracts
                </button>
                ) to test abstention.
              </p>
            </div>
          </div>
        </div>
      ) : (
        /* Retrieval Evaluation Dashboard */
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-[#111827] p-5">
            <div>
              <h3 className="text-base font-bold text-white">
                Live Retrieval Accuracy & Faithfulness Benchmark
              </h3>
              <p className="text-xs text-[#94A3B8]">
                Executes real queries against `{repositoryName}`, measuring Precision, Recall, Line-Level Citation Accuracy, Answer Faithfulness, Unsupported-Answer Rate, and Latency.
              </p>
            </div>
            <button
              onClick={handleRunEvaluation}
              disabled={runningEval}
              className="flex items-center gap-2 rounded-xl bg-[#22C55E] px-5 py-2.5 text-xs font-bold text-slate-950 shadow-lg hover:opacity-95 disabled:opacity-50"
            >
              {runningEval ? (
                <>
                  <RefreshCw className="h-4 w-4 animate-spin" />
                  Executing Live Benchmark...
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" />
                  Run Live Evaluation Benchmark
                </>
              )}
            </button>
          </div>

          {evalData?.summary_metrics && (
            <>
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
                {[
                  {
                    label: "Retrieval Precision",
                    value: `${evalData.summary_metrics.retrieval_precision}%`,
                    color: "text-[#6366F1]",
                  },
                  {
                    label: "Retrieval Recall",
                    value: `${evalData.summary_metrics.retrieval_recall}%`,
                    color: "text-[#06B6D4]",
                  },
                  {
                    label: "Citation Accuracy",
                    value: `${evalData.summary_metrics.citation_accuracy}%`,
                    color: "text-[#22C55E]",
                  },
                  {
                    label: "Answer Faithfulness",
                    value: `${evalData.summary_metrics.answer_faithfulness}%`,
                    color: "text-[#22C55E]",
                  },
                  {
                    label: "Unsupported Rate",
                    value: `${evalData.summary_metrics.unsupported_answer_rate}%`,
                    color: "text-[#F59E0B]",
                  },
                  {
                    label: "Avg Latency",
                    value: `${evalData.summary_metrics.average_latency_ms} ms`,
                    color: "text-slate-200",
                  },
                ].map((m) => (
                  <div
                    key={m.label}
                    className="rounded-2xl border border-slate-800 bg-[#111827] p-4"
                  >
                    <div className="text-[11px] font-medium text-[#94A3B8]">
                      {m.label}
                    </div>
                    <div className={`mt-1 font-mono text-2xl font-bold ${m.color}`}>
                      {m.value}
                    </div>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
                {/* Bar Chart */}
                <div className="rounded-2xl border border-slate-800 bg-[#111827] p-5">
                  <h4 className="mb-4 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Executed Benchmark Scores (%)
                  </h4>
                  <div className="h-60">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={evalChartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="name" stroke="#94A3B8" fontSize={11} />
                        <YAxis domain={[0, 100]} stroke="#94A3B8" fontSize={11} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#0B1020",
                            borderColor: "#334155",
                            fontSize: "12px",
                          }}
                        />
                        <Bar dataKey="score" fill="#6366F1" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Benchmark Cases Table */}
                <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-[#111827] p-5 lg:col-span-2">
                  <h4 className="mb-4 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Per-Question Retrieval & Citation Verification Results
                  </h4>
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-[#94A3B8]">
                        <th className="pb-2">Question</th>
                        <th className="pb-2">Expected Source</th>
                        <th className="pb-2">Top Retrieved Citation</th>
                        <th className="pb-2">Faithfulness</th>
                        <th className="pb-2">Latency</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {(evalData.cases || []).map((c: any) => (
                        <tr key={c.id} className="text-slate-200">
                          <td className="py-2.5 pr-3">
                            <div className="font-medium">{c.question}</div>
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                              {c.difficulty}
                            </span>
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-400">
                            {c.expected_source_file === "NONE"
                              ? "NONE (Negative Control)"
                              : `${c.expected_source_file} (L${c.expected_start_line}–L${c.expected_end_line})`}
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-[11px] text-[#22C55E]">
                            {c.top_citation}
                          </td>
                          <td className="py-2.5 pr-3 font-mono">
                            {Math.round((c.faithfulness || 0) * 100)}%
                          </td>
                          <td className="py-2.5 font-mono text-slate-400">
                            {c.latency_ms}ms
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
