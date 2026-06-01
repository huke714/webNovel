"use client";

import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type RefObject } from "react";
import type { WorkbenchExportProps, WorkbenchImportProps } from "@/components/workbench/WorkbenchShell";
import { ExportPanel } from "@/components/shared/ExportPanel";
import { ImportPanel } from "@/components/shared/ImportPanel";
import { DataIcon, ChevronRightIcon } from "@/components/workbench/SidebarIcons";

type Section = "import" | "export" | null;

export type DataTransferMenuProps = WorkbenchExportProps &
  WorkbenchImportProps & {
    compact?: boolean;
    collapsed?: boolean;
    sheet?: boolean;
    embedded?: boolean;
    onSheetClose?: () => void;
  };

function useCompactFlyoutStyle(
  open: boolean,
  compact: boolean | undefined,
  triggerRef: RefObject<HTMLButtonElement | null>,
  dropdownRef: RefObject<HTMLDivElement | null>,
  activeSection: Section
) {
  const [style, setStyle] = useState<CSSProperties>({});

  useLayoutEffect(() => {
    if (!open || !compact) {
      setStyle({});
      return;
    }

    const update = () => {
      const trigger = triggerRef.current;
      if (!trigger) return;

      const rect = trigger.getBoundingClientRect();
      const gap = 10;
      const pad = 12;
      const width = Math.min(352, Math.max(280, window.innerWidth - rect.right - gap - pad));
      const maxHeight = Math.min(window.innerHeight * 0.62, 520);

      let top = rect.top;
      const left = rect.right + gap;
      const bottomAlignedTop = rect.bottom - maxHeight;

      if (bottomAlignedTop >= pad) {
        top = bottomAlignedTop;
      } else if (top + maxHeight > window.innerHeight - pad) {
        top = Math.max(pad, window.innerHeight - maxHeight - pad);
      }

      const heightLimit = Math.min(maxHeight, window.innerHeight - top - pad);

      setStyle({
        position: "fixed",
        top,
        left,
        width,
        maxHeight: heightLimit,
      });
    };

    update();
    const dropdown = dropdownRef.current;
    const observer = dropdown ? new ResizeObserver(update) : null;
    observer?.observe(dropdown);
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
    };
  }, [activeSection, compact, dropdownRef, open, triggerRef]);

  return style;
}

export function DataTransferMenu({
  generatedCount,
  chapterCount,
  chapters,
  activeBtn,
  actionBusy,
  onExport,
  onExportOutline,
  onImport,
  compact,
  collapsed,
  sheet,
  embedded,
  onSheetClose,
}: DataTransferMenuProps) {
  const [open, setOpen] = useState(Boolean(embedded || sheet));
  const [activeSection, setActiveSection] = useState<Section>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const flyoutStyle = useCompactFlyoutStyle(open, compact, triggerRef, dropdownRef, activeSection);

  useEffect(() => {
    if (!open || sheet || embedded) return;
    const onDoc = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) {
        setOpen(false);
        setActiveSection(null);
      }
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [embedded, open, sheet]);

  useEffect(() => {
    if (embedded) {
      setOpen(true);
      return;
    }
    if (sheet) {
      setOpen(true);
      return;
    }
    setOpen(false);
    setActiveSection(null);
  }, [embedded, sheet]);

  const closeMenu = () => {
    setOpen(false);
    setActiveSection(null);
    onSheetClose?.();
  };

  const toggleSection = (section: Section) => {
    setActiveSection((current) => (current === section ? null : section));
  };

  const triggerLabel = compact ? "数据" : "数据 ▾";

  const panel = open ? (
    <div
      ref={dropdownRef}
      className={`data-transfer-menu__dropdown${sheet ? " data-transfer-menu__dropdown--sheet" : ""}${
        compact && !sheet && !embedded ? " data-transfer-menu__dropdown--flyout" : ""
      }`}
      style={compact && !sheet && !embedded ? flyoutStyle : undefined}
      role="menu"
    >
      <div className="data-transfer-menu__header">
        <div>
          <span className="export-menu__eyebrow">Data</span>
          <h3>导入与导出</h3>
        </div>
        <span className="export-menu__summary">当前 {chapterCount} 章</span>
      </div>

      <div className="data-transfer-menu__sections">
        <div className={`data-transfer-menu__section${activeSection === "import" ? " is-open" : ""}`}>
          <button
            type="button"
            className="data-transfer-menu__section-head"
            aria-expanded={activeSection === "import"}
            onClick={() => toggleSection("import")}
          >
            <span className="data-transfer-menu__section-icon" aria-hidden>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="17 8 12 3 7 8" />
                <line x1="12" x2="12" y1="3" y2="15" />
              </svg>
            </span>
            <span className="data-transfer-menu__section-label">导入数据</span>
            <ChevronRightIcon className="data-transfer-menu__section-chevron" />
          </button>
          {activeSection === "import" ? (
            <ImportPanel
              embedded
              chapterCount={chapterCount}
              activeBtn={activeBtn}
              actionBusy={actionBusy}
              onImport={onImport}
              onClose={closeMenu}
            />
          ) : null}
        </div>

        <div className={`data-transfer-menu__section${activeSection === "export" ? " is-open" : ""}`}>
          <button
            type="button"
            className="data-transfer-menu__section-head"
            aria-expanded={activeSection === "export"}
            onClick={() => toggleSection("export")}
          >
            <span className="data-transfer-menu__section-icon" aria-hidden>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="7 10 12 15 17 10" />
                <line x1="12" x2="12" y1="15" y2="3" />
              </svg>
            </span>
            <span className="data-transfer-menu__section-label">导出数据</span>
            <ChevronRightIcon className="data-transfer-menu__section-chevron" />
          </button>
          {activeSection === "export" ? (
            <ExportPanel
              embedded
              generatedCount={generatedCount}
              chapterCount={chapterCount}
              chapters={chapters}
              activeBtn={activeBtn}
              actionBusy={actionBusy}
              onExport={onExport}
              onExportOutline={onExportOutline}
              onClose={closeMenu}
            />
          ) : null}
        </div>
      </div>

      <div className="data-transfer-menu__roadmap" aria-label="即将推出">
        <button type="button" className="data-transfer-menu__roadmap-item" disabled>
          <span>备份恢复</span>
          <small>即将推出</small>
        </button>
        <button type="button" className="data-transfer-menu__roadmap-item" disabled>
          <span>云同步</span>
          <small>即将推出</small>
        </button>
      </div>
    </div>
  ) : null;

  if (sheet) {
    return (
      <div className="data-transfer-menu data-transfer-menu--sheet" ref={rootRef}>
        {panel}
      </div>
    );
  }

  if (embedded) {
    return (
      <div className="data-transfer-menu data-transfer-menu--embedded" ref={rootRef}>
        {panel}
      </div>
    );
  }

  return (
    <div
      className={`data-transfer-menu${compact ? " data-transfer-menu--compact" : ""}`}
      ref={rootRef}
    >
      <button
        ref={triggerRef}
        type="button"
        className={
          compact
            ? `sidebar-item sidebar-item--button sidebar-item--system${open ? " sidebar-item--menu-open" : ""}`
            : "btn btn-ghost data-transfer-menu__inline-trigger"
        }
        aria-expanded={open}
        aria-haspopup="menu"
        title={compact && collapsed ? "数据" : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        {compact ? (
          <>
            <span className="sidebar-item__icon" aria-hidden>
              <DataIcon />
            </span>
            {!collapsed ? (
              <>
                <span className="sidebar-item__label">数据</span>
                <ChevronRightIcon className={`sidebar-item__chevron${open ? " is-open" : ""}`} />
              </>
            ) : null}
          </>
        ) : (
          triggerLabel
        )}
      </button>
      {panel}
    </div>
  );
}
