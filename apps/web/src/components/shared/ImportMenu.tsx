"use client";

import { useEffect, useRef, useState } from "react";
import { ImportPanel, type ImportPanelProps } from "@/components/shared/ImportPanel";

export type ImportMode = "append" | "replace";

type Props = ImportPanelProps & {
  compact?: boolean;
};

export function ImportMenu({ chapterCount, activeBtn, actionBusy, onImport, compact }: Props) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDoc = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  return (
    <div className={`export-menu import-menu${compact ? " export-menu--compact" : ""}`} ref={rootRef}>
      <button
        type="button"
        className={compact ? `sidebar-item sidebar-item--button sidebar-item--secondary${open ? " sidebar-item--active" : ""}` : "btn btn-ghost"}
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        {compact ? (
          <>
            <span className="sidebar-item__icon" aria-hidden>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="17 8 12 3 7 8" />
                <line x1="12" x2="12" y1="3" y2="15" />
              </svg>
            </span>
            <span className="sidebar-item__label">导入</span>
          </>
        ) : (
          "导入 ▾"
        )}
      </button>
      {open ? (
        <div className="export-menu__dropdown" role="menu">
          <ImportPanel
            chapterCount={chapterCount}
            activeBtn={activeBtn}
            actionBusy={actionBusy}
            onImport={onImport}
            onClose={() => setOpen(false)}
          />
        </div>
      ) : null}
    </div>
  );
}
