"use client";

import React, { useState } from "react";
import { X, FileCode, Copy, Check, Layers } from "lucide-react";

interface SourceCodeModalProps {
  isOpen: boolean;
  onClose: () => void;
  fileData: {
    file_path: string;
    language: string;
    line_count: number;
    module_role?: string;
    start_line: number;
    end_line: number;
    content: string;
    full_content?: string;
    symbols?: Array<{
      name: string;
      symbol_type: string;
      start_line: number;
      end_line: number;
      signature?: string;
    }>;
  } | null;
  loading?: boolean;
}

export default function SourceCodeModal({
  isOpen,
  onClose,
  fileData,
  loading,
}: SourceCodeModalProps) {
  const [copied, setCopied] = useState(false);
  const [showFullFile, setShowFullFile] = useState(false);

  if (!isOpen) return null;

  const displayContent =
    showFullFile && fileData?.full_content
      ? fileData.full_content
      : fileData?.content || "";
  const lines = displayContent.split("\n");
  const baseLine = showFullFile ? 1 : fileData?.start_line || 1;

  const handleCopy = () => {
    navigator.clipboard.writeText(displayContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        className="cp-animate-fade-up flex max-h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-md border border-[var(--cp-border)] bg-[var(--cp-bg-elevated)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--cp-border)] bg-[var(--cp-bg)] px-5 py-3.5">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[4px] border border-[#C7F36B]/35 bg-[#C7F36B]/10 text-[#C7F36B]">
              <FileCode className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="truncate font-mono text-xs font-semibold text-[var(--cp-text)] sm:text-sm">
                  {fileData?.file_path || "Loading source file..."}
                </h3>
                {fileData?.language && (
                  <span className="rounded-[3px] border border-[#55D9C5]/35 bg-[#55D9C5]/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#55D9C5]">
                    {fileData.language}
                  </span>
                )}
                {fileData?.module_role && (
                  <span className="rounded-[3px] border border-[var(--cp-border)] bg-[var(--cp-surface)] px-2 py-0.5 font-mono text-[10px] uppercase text-[var(--cp-text-secondary)]">
                    {fileData.module_role}
                  </span>
                )}
              </div>
              {fileData && (
                <p className="mt-0.5 font-mono text-[11px] text-[var(--cp-text-muted)]">
                  CITED RANGE:{" "}
                  <span className="font-semibold text-[#C7F36B]">
                    L{fileData.start_line}–L{fileData.end_line}
                  </span>{" "}
                  / {fileData.line_count} LINES
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            {fileData?.full_content && (
              <button
                onClick={() => setShowFullFile(!showFullFile)}
                className="cp-btn-secondary px-2.5 py-1.5 font-mono text-[11px]"
              >
                {showFullFile ? "Cited Range" : "Full File"}
              </button>
            )}
            <button
              onClick={handleCopy}
              className="cp-btn-secondary inline-flex items-center gap-1.5 px-2.5 py-1.5 font-mono text-[11px]"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-[#C7F36B]" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  <span>Copy</span>
                </>
              )}
            </button>
            <button
              onClick={onClose}
              aria-label="Close source viewer"
              className="rounded-[4px] p-1.5 text-[var(--cp-text-muted)] transition hover:bg-[var(--cp-surface)] hover:text-[var(--cp-text)]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        {loading ? (
          <div className="flex h-64 items-center justify-center font-mono text-xs text-[var(--cp-text-secondary)]">
            Fetching verified source lines from indexed repository...
          </div>
        ) : (
          <div className="grid flex-1 grid-cols-1 overflow-hidden lg:grid-cols-4">
            {/* Code Viewer (always obsidian dark for optimal syntax contrast) */}
            <div className="overflow-auto bg-[#0C100D] p-4 font-mono text-xs leading-relaxed lg:col-span-3">
              {lines.map((line, i) => {
                const lineNum = baseLine + i;
                const isHighlighted =
                  fileData &&
                  lineNum >= fileData.start_line &&
                  lineNum <= fileData.end_line;
                return (
                  <div
                    key={lineNum}
                    className={`flex px-2 py-0.5 ${
                      isHighlighted
                        ? "border-l-2 border-[#C7F36B] bg-[#C7F36B]/10"
                        : ""
                    }`}
                  >
                    <span className="w-12 shrink-0 select-none pr-4 text-right text-[#637062]">
                      {lineNum}
                    </span>
                    <span className="whitespace-pre text-[#E8EDE7]">{line || " "}</span>
                  </div>
                );
              })}
            </div>

            {/* Extracted AST Symbols Sidebar */}
            <div className="overflow-y-auto border-t border-[var(--cp-border)] bg-[var(--cp-bg-elevated)] p-4 lg:border-l lg:border-t-0">
              <div className="mb-3 flex items-center gap-2 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--cp-text-secondary)]">
                <Layers className="h-3.5 w-3.5 text-[#55D9C5]" />
                <span>Extracted AST Symbols</span>
              </div>
              {fileData?.symbols && fileData.symbols.length > 0 ? (
                <div className="space-y-2">
                  {fileData.symbols.map((sym, idx) => (
                    <div
                      key={idx}
                      className="rounded-[4px] border border-[var(--cp-border)] bg-[var(--cp-bg)] p-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono font-semibold text-[var(--cp-text)]">
                          {sym.name}
                        </span>
                        <span className="shrink-0 rounded-[3px] bg-[#C7F36B]/15 px-1.5 py-0.5 font-mono text-[9px] uppercase text-[#C7F36B]">
                          {sym.symbol_type}
                        </span>
                      </div>
                      <div className="mt-1 font-mono text-[10px] text-[var(--cp-text-muted)]">
                        Lines {sym.start_line}–{sym.end_line}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="font-mono text-[11px] text-[var(--cp-text-muted)]">
                  Module-level file chunk indexed.
                </p>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
