"use client";

import React from "react";

interface BrandLogoProps {
  compact?: boolean;
  subtitle?: string;
}

export default function BrandLogo({ compact = false, subtitle }: BrandLogoProps) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      {/* Custom geometric CodePilot mark: precision AST bracket + lime intelligence vector */}
      <div className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-[5px] border border-[#C7F36B]/40 bg-[#101411]">
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          {/* Outer architectural bracket */}
          <path
            d="M8 4H5.5C4.67 4 4 4.67 4 5.5V18.5C4 19.33 4.67 20 5.5 20H8"
            stroke="#849B83"
            strokeWidth="1.75"
            strokeLinecap="square"
          />
          <path
            d="M16 4H18.5C19.33 4 20 4.67 20 5.5V18.5C20 19.33 19.33 20 18.5 20H16"
            stroke="#849B83"
            strokeWidth="1.75"
            strokeLinecap="square"
          />
          {/* Core dependency vector + signal node */}
          <path
            d="M8.5 14.5L12 8.5L15.5 14.5"
            stroke="#C7F36B"
            strokeWidth="2"
            strokeLinecap="square"
            strokeLinejoin="miter"
          />
          <circle cx="12" cy="15.5" r="1.75" fill="#55D9C5" />
        </svg>
      </div>

      {!compact && (
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 font-display text-sm font-bold tracking-tight text-[var(--cp-text)]">
            <span>CODEPILOT</span>
            <span className="rounded-[3px] bg-[#C7F36B] px-1.5 py-0.5 font-mono text-[9px] font-bold tracking-wider text-[#101411]">
              AI
            </span>
          </div>
          {subtitle && (
            <div className="truncate font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--cp-text-muted)]">
              {subtitle}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
