"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { DataTransferMenu } from "@/components/shared/DataTransferMenu";
import type { WorkbenchExportProps, WorkbenchImportProps } from "@/components/workbench/WorkbenchShell";
import { MoreIcon, SettingsIcon } from "@/components/workbench/SidebarIcons";

type Props = {
  settingsHref: string;
  activePath?: string;
  exportProps?: WorkbenchExportProps;
  importProps?: WorkbenchImportProps;
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

export function MobileNavOverflow({
  settingsHref,
  activePath,
  exportProps,
  importProps,
  open,
  onOpenChange,
}: Props) {
  const pathname = usePathname();
  const isSettingsActive = activePath?.includes("/settings") ?? pathname.includes("/settings");

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onOpenChange(false);
    };
    document.addEventListener("keydown", onKeyDown);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [onOpenChange, open]);

  return (
    <>
      <button
        type="button"
        className={`sidebar-item sidebar-item--mobile-overflow${open ? " sidebar-item--active" : ""}`}
        aria-label="更多"
        aria-expanded={open}
        onClick={() => onOpenChange(!open)}
      >
        <span className="sidebar-item__icon" aria-hidden>
          <MoreIcon />
        </span>
        <span className="sidebar-item__label">更多</span>
      </button>

      {open ? (
        <div className="mobile-nav-sheet-root" role="presentation">
          <button
            type="button"
            className="mobile-nav-sheet-backdrop"
            aria-label="关闭菜单"
            onClick={() => onOpenChange(false)}
          />
          <div className="mobile-nav-sheet" role="dialog" aria-label="更多功能">
            <header className="mobile-nav-sheet__header">
              <h2>本书</h2>
              <button type="button" className="mobile-nav-sheet__close" onClick={() => onOpenChange(false)}>
                ×
              </button>
            </header>

            <div className="mobile-nav-sheet__body">
              {exportProps && importProps ? (
                <DataTransferMenu
                  {...exportProps}
                  {...importProps}
                  sheet
                  onSheetClose={() => onOpenChange(false)}
                />
              ) : null}

              <Link
                href={settingsHref}
                className={`mobile-nav-sheet__link${isSettingsActive ? " is-active" : ""}`}
                onClick={() => onOpenChange(false)}
              >
                <span className="sidebar-item__icon" aria-hidden>
                  <SettingsIcon />
                </span>
                <span>设置</span>
              </Link>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
