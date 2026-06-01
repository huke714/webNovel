"use client";

import { useCallback, useEffect, useState, type ButtonHTMLAttributes } from "react";

export type ActionStatusState = {
  phase: "loading" | "success" | "error";
  message: string;
} | null;

export function useActionFeedback(autoDismissMs = 6000) {
  const [status, setStatus] = useState<ActionStatusState>(null);

  useEffect(() => {
    if (status?.phase === "success" && autoDismissMs > 0) {
      const t = window.setTimeout(() => setStatus(null), autoDismissMs);
      return () => window.clearTimeout(t);
    }
  }, [status, autoDismissMs]);

  const clear = useCallback(() => setStatus(null), []);

  const run = useCallback(
    async (
      loadingMessage: string,
      fn: () => Promise<string | void>,
      successMessage?: string
    ) => {
      setStatus({ phase: "loading", message: loadingMessage });
      try {
        const result = await fn();
        const msg = typeof result === "string" ? result : successMessage ?? "操作完成";
        setStatus({ phase: "success", message: msg });
        return true;
      } catch (e) {
        setStatus({
          phase: "error",
          message: e instanceof Error ? e.message : "操作失败",
        });
        return false;
      }
    },
    []
  );

  return { status, setStatus, run, clear };
}

export function ActionStatusBar({
  status,
  onDismiss,
}: {
  status: ActionStatusState;
  onDismiss?: () => void;
}) {
  if (!status) return null;

  const phaseClass =
    status.phase === "loading"
      ? "action-status--loading"
      : status.phase === "success"
        ? "action-status--success"
        : "action-status--error";

  return (
    <div className={`action-status ${phaseClass}`} role="status" aria-live="polite">
      {status.phase === "loading" && <span className="spinner" aria-hidden />}
      <span className="action-status__message">{status.message}</span>
      {onDismiss && status.phase !== "loading" && (
        <button type="button" className="action-status__dismiss" aria-label="Dismiss" title="Dismiss" onClick={onDismiss}>
          ×
        </button>
      )}
    </div>
  );
}

/** 忙碌态追加流水光影 class */
export function busyBtnClass(className = "btn", busy?: boolean) {
  return busy ? `${className} btn-busy`.trim() : className;
}

type BusyButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  busy?: boolean;
  busyLabel?: string;
};

export function BusyButton({
  busy,
  busyLabel,
  children,
  disabled,
  className = "btn",
  ...props
}: BusyButtonProps) {
  return (
    <button
      type="button"
      className={busyBtnClass(className, busy)}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...props}
    >
      <span className="btn-busy-label">{busy && busyLabel ? busyLabel : children}</span>
    </button>
  );
}
