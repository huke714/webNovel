"use client";

import { useEffect, type ReactNode } from "react";
import { PaneErrorBoundary } from "@/components/panels/PaneErrorBoundary";

type Props = {
  open: boolean;
  title: string;
  subtitle?: string;
  children: ReactNode;
  onClose: () => void;
};

export function SlidePane({ open, title, subtitle, children, onClose }: Props) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="slide-pane-root slide-pane-root--open" role="presentation">
      <button type="button" className="slide-pane-backdrop" aria-label="关闭面板" onClick={onClose} />
      <aside className="slide-pane slide-pane--open" role="dialog" aria-modal="true" aria-label={title}>
        <header className="slide-pane-header">
          <div>
            <h2>{title}</h2>
            {subtitle ? <p>{subtitle}</p> : null}
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
            关闭
          </button>
        </header>
        <div className="slide-pane-body">
          <PaneErrorBoundary label={title}>{children}</PaneErrorBoundary>
        </div>
      </aside>
    </div>
  );
}
