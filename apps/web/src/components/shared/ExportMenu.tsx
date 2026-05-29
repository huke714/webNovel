"use client";

import { useEffect, useRef, useState } from "react";
import { BusyButton } from "@/components/ActionStatus";

type Format = "txt" | "md" | "docx";

type Props = {
  generatedCount: number;
  chapterCount: number;
  activeBtn: string | null;
  actionBusy: boolean;
  onExport: (format: Format) => void;
  onExportOutline?: (format: Format) => void;
  /** Compact trigger for sidebar */
  compact?: boolean;
};

export function ExportMenu({
  generatedCount,
  chapterCount,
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

  const bodyDisabled = actionBusy || generatedCount === 0;
  const outlineDisabled = actionBusy || chapterCount === 0;

  return (
    <div className={`export-menu${compact ? " export-menu--compact" : ""}`} ref={rootRef}>
      <button
        type="button"
        className={compact ? "sidebar-item sidebar-item--button" : "btn btn-ghost"}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {compact ? (
          <>
            <span className="sidebar-item__icon" aria-hidden>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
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
          <p className="export-menu__hint">
            正文 {generatedCount}/{chapterCount} 章
          </p>
          <div className="export-menu__group">
            <span>正文</span>
            {(["txt", "md", "docx"] as Format[]).map((format) => (
              <BusyButton
                key={`body-${format}`}
                type="button"
                className="btn btn-ghost btn-sm"
                role="menuitem"
                disabled={bodyDisabled}
                busy={activeBtn === `export-${format}`}
                busyLabel="导出中…"
                onClick={() => {
                  setOpen(false);
                  onExport(format);
                }}
              >
                {format.toUpperCase()}
              </BusyButton>
            ))}
          </div>
          {onExportOutline ? (
            <div className="export-menu__group">
              <span>大纲</span>
              {(["txt", "md", "docx"] as Format[]).map((format) => (
                <BusyButton
                  key={`outline-${format}`}
                  type="button"
                  className="btn btn-ghost btn-sm"
                  role="menuitem"
                  disabled={outlineDisabled}
                  busy={activeBtn === `export-outline-${format}`}
                  busyLabel="导出中…"
                  onClick={() => {
                    setOpen(false);
                    onExportOutline(format);
                  }}
                >
                  {format.toUpperCase()}
                </BusyButton>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
