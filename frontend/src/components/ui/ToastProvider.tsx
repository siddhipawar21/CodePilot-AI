"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import { CheckCircle2, AlertTriangle, Info, X, ShieldAlert } from "lucide-react";

type ToastKind = "success" | "info" | "warning" | "error";

interface ToastItem {
  id: string;
  kind: ToastKind;
  title: string;
  detail?: string;
}

interface ToastContextValue {
  pushToast: (toast: Omit<ToastItem, "id">) => void;
}

const ToastContext = createContext<ToastContextValue>({
  pushToast: () => {},
});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const pushToast = useCallback((toast: Omit<ToastItem, "id">) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setItems((prev) => [...prev.slice(-3), { ...toast, id }]);
    setTimeout(() => {
      setItems((prev) => prev.filter((item) => item.id !== id));
    }, 4200);
  }, []);

  const dismiss = (id: string) => {
    setItems((prev) => prev.filter((item) => item.id !== id));
  };

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed bottom-5 right-5 z-[70] flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
      >
        {items.map((item) => {
          const borderAccent =
            item.kind === "success"
              ? "border-l-[#C7F36B]"
              : item.kind === "info"
              ? "border-l-[#55D9C5]"
              : item.kind === "warning"
              ? "border-l-[#E8A85B]"
              : "border-l-[#E86B6B]";
          const Icon =
            item.kind === "success"
              ? CheckCircle2
              : item.kind === "info"
              ? Info
              : item.kind === "warning"
              ? AlertTriangle
              : ShieldAlert;
          const iconColor =
            item.kind === "success"
              ? "text-[#C7F36B]"
              : item.kind === "info"
              ? "text-[#55D9C5]"
              : item.kind === "warning"
              ? "text-[#E8A85B]"
              : "text-[#E86B6B]";

          return (
            <div
              key={item.id}
              className={`cp-animate-fade-up pointer-events-auto flex items-start gap-3 rounded-md border border-[var(--cp-border)] border-l-2 ${borderAccent} bg-[var(--cp-bg-elevated)] p-3.5 shadow-lg`}
            >
              <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconColor}`} />
              <div className="min-w-0 flex-1">
                <div className="font-mono text-xs font-semibold text-[var(--cp-text)]">
                  {item.title}
                </div>
                {item.detail && (
                  <p className="mt-0.5 text-[11px] leading-relaxed text-[var(--cp-text-secondary)]">
                    {item.detail}
                  </p>
                )}
              </div>
              <button
                onClick={() => dismiss(item.id)}
                aria-label="Dismiss notification"
                className="text-[var(--cp-text-muted)] transition hover:text-[var(--cp-text)]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
