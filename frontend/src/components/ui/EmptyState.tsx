"use client";

import React from "react";
import { ArrowRight } from "lucide-react";

interface EmptyStateProps {
  kicker?: string;
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
  icon?: React.ComponentType<{ className?: string }>;
}

export default function EmptyState({
  kicker = "READY FOR ANALYSIS",
  title,
  description,
  actionLabel,
  onAction,
  icon: Icon,
}: EmptyStateProps) {
  return (
    <div className="cp-grid-fine flex flex-col items-start justify-between gap-4 rounded-md border border-dashed border-[var(--cp-border)] bg-[var(--cp-bg-elevated)]/80 p-8 sm:flex-row sm:items-center">
      <div className="max-w-lg space-y-1.5">
        <div className="flex items-center gap-2">
          {Icon && <Icon className="h-4 w-4 text-[#C7F36B]" />}
          <span className="cp-kicker">{kicker}</span>
        </div>
        <h3 className="font-display text-base font-semibold text-[var(--cp-text)]">{title}</h3>
        <p className="text-xs leading-relaxed text-[var(--cp-text-secondary)]">{description}</p>
      </div>
      {actionLabel && onAction && (
        <button
          onClick={onAction}
          className="cp-btn-primary inline-flex shrink-0 items-center gap-2 px-4 py-2 text-xs"
        >
          <span>{actionLabel}</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
}
