"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Search,
  LayoutDashboard,
  FolderGit2,
  MessageSquareCode,
  Network,
  GitCommit,
  Bug,
  GitPullRequest,
  FlaskConical,
  ShieldAlert,
  GraduationCap,
  Bot,
  ShieldCheck,
  Settings,
  FileCode,
  CornerDownLeft,
  X,
} from "lucide-react";
import { RepositoryItem } from "@/lib/api";

export interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onNavigate: (tabId: string) => void;
  repositories: RepositoryItem[];
  selectedRepoId: number;
  onSelectRepo: (repoId: number) => void;
  importantFiles: string[];
  onInspectFile: (filePath: string) => void;
}

interface CommandItem {
  id: string;
  group: "Navigation" | "Repositories" | "Important Files";
  label: string;
  hint: string;
  icon: React.ComponentType<{ className?: string }>;
  action: () => void;
}

export default function CommandPalette({
  isOpen,
  onClose,
  onNavigate,
  repositories,
  selectedRepoId,
  onSelectRepo,
  importantFiles,
  onInspectFile,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (isOpen) {
      setQuery("");
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [isOpen]);

  const items: CommandItem[] = useMemo(() => {
    const navItems: CommandItem[] = [
      { id: "nav-overview", group: "Navigation", label: "Go to Command Center Overview", hint: "Dashboard & real telemetry", icon: LayoutDashboard, action: () => onNavigate("overview") },
      { id: "nav-repos", group: "Navigation", label: "Analyze / Ingest Repository", hint: "Connect GitHub repository", icon: FolderGit2, action: () => onNavigate("repositories") },
      { id: "nav-chat", group: "Navigation", label: "Open Repository Intelligence (RAG)", hint: "Ask questions with citations", icon: MessageSquareCode, action: () => onNavigate("chat") },
      { id: "nav-arch", group: "Navigation", label: "Open Architecture Explorer", hint: "Interactive dependency & API graph", icon: Network, action: () => onNavigate("architecture") },
      { id: "nav-change", group: "Navigation", label: "Open Change Intelligence", hint: "Git diff, blast radius & risk score", icon: GitCommit, action: () => onNavigate("change_intelligence") },
      { id: "nav-bugs", group: "Navigation", label: "Open Bug Detective", hint: "AST defects & stack trace tracing", icon: Bug, action: () => onNavigate("bugs") },
      { id: "nav-review", group: "Navigation", label: "Open Code Review", hint: "Diff & PR quality audit", icon: GitPullRequest, action: () => onNavigate("code_review") },
      { id: "nav-testforge", group: "Navigation", label: "Open TestForge AI", hint: "Generate & run isolated tests", icon: FlaskConical, action: () => onNavigate("testforge") },
      { id: "nav-security", group: "Navigation", label: "Open Security Auditor", hint: "12-category vulnerability scan", icon: ShieldAlert, action: () => onNavigate("security") },
      { id: "nav-onboard", group: "Navigation", label: "Open Developer Onboarding", hint: "5 guided learning paths", icon: GraduationCap, action: () => onNavigate("onboarding") },
      { id: "nav-agent", group: "Navigation", label: "Launch CodePilot Agent Mode", hint: "Plan, patch, test & prepare PR", icon: Bot, action: () => onNavigate("agent") },
      { id: "nav-mcp", group: "Navigation", label: "Open MCP Actions & Approvals", hint: "Human-in-the-loop write queue", icon: ShieldCheck, action: () => onNavigate("github_actions") },
      { id: "nav-settings", group: "Navigation", label: "Open System Settings", hint: "Connectivity & security guardrails", icon: Settings, action: () => onNavigate("settings") },
    ];

    const repoItems: CommandItem[] = repositories.map((repo) => ({
      id: `repo-${repo.id}`,
      group: "Repositories",
      label: repo.full_name,
      hint: `${repo.file_count} files • ${repo.primary_language}${repo.id === selectedRepoId ? " (active)" : ""}`,
      icon: FolderGit2,
      action: () => onSelectRepo(repo.id),
    }));

    const fileItems: CommandItem[] = importantFiles.slice(0, 12).map((fp) => ({
      id: `file-${fp}`,
      group: "Important Files",
      label: fp,
      hint: "Inspect source & AST symbols",
      icon: FileCode,
      action: () => onInspectFile(fp),
    }));

    const all = [...navItems, ...repoItems, ...fileItems];
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.hint.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q)
    );
  }, [query, repositories, selectedRepoId, importantFiles, onNavigate, onSelectRepo, onInspectFile]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIndex((prev) => (items.length ? (prev + 1) % items.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex((prev) => (items.length ? (prev - 1 + items.length) % items.length : 0));
      } else if (e.key === "Enter" && items[selectedIndex]) {
        e.preventDefault();
        items[selectedIndex].action();
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, items, selectedIndex, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-[65] flex items-start justify-center bg-black/70 px-4 pt-[12vh] backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        className="cp-animate-fade-up w-full max-w-xl overflow-hidden rounded-md border border-[var(--cp-border)] bg-[var(--cp-bg-elevated)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-[var(--cp-border)] px-4 py-3">
          <Search className="h-4 w-4 text-[#C7F36B]" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to module, switch repository, or inspect source file..."
            className="flex-1 bg-transparent font-mono text-xs text-[var(--cp-text)] placeholder-[var(--cp-text-muted)] focus:outline-none"
          />
          <button
            onClick={onClose}
            aria-label="Close command palette"
            className="rounded border border-[var(--cp-border)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--cp-text-muted)] hover:text-[var(--cp-text)]"
          >
            ESC
          </button>
        </div>

        <div className="max-h-[380px] overflow-y-auto p-2">
          {items.length === 0 ? (
            <div className="py-10 text-center font-mono text-xs text-[var(--cp-text-muted)]">
              No matching command, repository, or file for &ldquo;{query}&rdquo;.
            </div>
          ) : (
            items.map((item, idx) => {
              const Icon = item.icon;
              const active = idx === selectedIndex;
              return (
                <button
                  key={item.id}
                  onMouseEnter={() => setSelectedIndex(idx)}
                  onClick={() => {
                    item.action();
                    onClose();
                  }}
                  className={`flex w-full items-center justify-between gap-3 rounded-[4px] px-3 py-2 text-left transition ${
                    active
                      ? "bg-[#C7F36B]/14 text-[var(--cp-text)]"
                      : "text-[var(--cp-text-secondary)] hover:bg-[var(--cp-surface)]"
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        active ? "text-[#C7F36B]" : "text-[var(--cp-text-muted)]"
                      }`}
                    />
                    <div className="min-w-0">
                      <div className="truncate text-xs font-medium text-[var(--cp-text)]">
                        {item.label}
                      </div>
                      <div className="truncate font-mono text-[10px] text-[var(--cp-text-muted)]">
                        {item.group} · {item.hint}
                      </div>
                    </div>
                  </div>
                  {active && <CornerDownLeft className="h-3.5 w-3.5 shrink-0 text-[#C7F36B]" />}
                </button>
              );
            })
          )}
        </div>

        <div className="flex items-center justify-between border-t border-[var(--cp-border)] bg-[var(--cp-bg)] px-4 py-2 font-mono text-[10px] text-[var(--cp-text-muted)]">
          <span>↑↓ Navigate · ↵ Execute · ESC Close</span>
          <span className="text-[#55D9C5]">CODEPILOT CMD</span>
        </div>
      </div>
    </div>
  );
}
