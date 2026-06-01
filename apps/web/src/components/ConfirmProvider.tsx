"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

type ConfirmOptions = {
  title?: string;
  message: string;
  confirmText?: string;
  cancelText?: string;
  tone?: "default" | "danger";
};

type ConfirmContextValue = (options: string | ConfirmOptions) => Promise<boolean>;

const ConfirmContext = createContext<ConfirmContextValue | null>(null);

function normalizeOptions(options: string | ConfirmOptions): Required<ConfirmOptions> {
  const message = typeof options === "string" ? options : options.message;
  const dangerous = /删除|清空|不可恢复|丢失|替换/.test(message);
  return {
    title:
      typeof options === "string"
        ? dangerous
          ? "确认高风险操作"
          : "请确认操作"
        : options.title || (dangerous ? "确认高风险操作" : "请确认操作"),
    message,
    confirmText:
      typeof options === "string"
        ? dangerous
          ? "确认删除"
          : "确认"
        : options.confirmText || (dangerous ? "确认删除" : "确认"),
    cancelText: typeof options === "string" ? "取消" : options.cancelText || "取消",
    tone:
      typeof options === "string"
        ? dangerous
          ? "danger"
          : "default"
        : options.tone || (dangerous ? "danger" : "default"),
  };
}

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [options, setOptions] = useState<Required<ConfirmOptions> | null>(null);
  const resolverRef = useRef<((value: boolean) => void) | null>(null);

  const close = useCallback((value: boolean) => {
    resolverRef.current?.(value);
    resolverRef.current = null;
    setOptions(null);
  }, []);

  const confirm = useCallback<ConfirmContextValue>((nextOptions) => {
    resolverRef.current?.(false);
    setOptions(normalizeOptions(nextOptions));
    return new Promise<boolean>((resolve) => {
      resolverRef.current = resolve;
    });
  }, []);

  useEffect(() => {
    if (!options) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") close(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [close, options]);

  const value = useMemo(() => confirm, [confirm]);

  return (
    <ConfirmContext.Provider value={value}>
      {children}
      {options ? (
        <div className="app-confirm-root" role="presentation">
          <button type="button" className="app-confirm-backdrop" aria-label="取消操作" onClick={() => close(false)} />
          <section
            className={`app-confirm-dialog${options.tone === "danger" ? " app-confirm-dialog--danger" : ""}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="app-confirm-title"
          >
            <div className="app-confirm-copy">
              <h2 id="app-confirm-title">{options.title}</h2>
              <p>{options.message}</p>
            </div>
            <div className="app-confirm-actions">
              <button type="button" className="btn btn-ghost" onClick={() => close(false)}>
                {options.cancelText}
              </button>
              <button
                type="button"
                className={`btn ${options.tone === "danger" ? "btn-danger app-confirm-danger-btn" : "btn-primary"}`}
                onClick={() => close(true)}
                autoFocus
              >
                {options.confirmText}
              </button>
            </div>
          </section>
        </div>
      ) : null}
    </ConfirmContext.Provider>
  );
}

export function useConfirm() {
  const ctx = useContext(ConfirmContext);
  if (!ctx) {
    throw new Error("useConfirm must be used within ConfirmProvider");
  }
  return ctx;
}
