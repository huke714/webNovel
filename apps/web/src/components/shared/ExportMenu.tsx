"use client";

import { useEffect, useRef, useState } from "react";
import { ExportPanel, type ExportPanelProps } from "@/components/shared/ExportPanel";

type Props = ExportPanelProps & {
  /** Compact trigger for sidebar */
  compact?: boolean;
};

export function ExportMenu({
  generatedCount,
  chapterCount,
  chapters,
  activeBtn,
  actionBusy,
  onExport,
  onExportOutline,
  compact,
}: Props) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  return (
    <div className={`export-menu${compact ? " export-menu--compact" : ""}`} ref={rootRef}>
      <button
        type="button"
        className={compact ? `sidebar-item sidebar-item--button sidebar-item--secondary${open ? " sidebar-item--active" : ""}` : "btn btn-ghost"}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {compact ? (
          <>
            <span className="sidebar-item__icon" aria-hidden>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="7 10 12 15 17 10" />
                <line x1="12" x2="12" y1="15" y2="3" />
              </svg>
            </span>
            <span className="sidebar-item__label">导出</span>
          </>
        ) : (
          "导出 ▾"
        )}
      </button>
      {open ? (
        <div className="export-menu__dropdown" role="menu">
          <ExportPanel
            generatedCount={generatedCount}
            chapterCount={chapterCount}
            chapters={chapters}
            activeBtn={activeBtn}
            actionBusy={actionBusy}
            onExport={onExport}
            onExportOutline={onExportOutline}
            onClose={() => setOpen(false)}
          />
        </div>
      ) : null}
    </div>
  );
}
