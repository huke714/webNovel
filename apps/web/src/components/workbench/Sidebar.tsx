"use client";

import { useState, useCallback, useEffect } from "react";
import { DataTransferMenu } from "@/components/shared/DataTransferMenu";
import type { WorkbenchExportProps, WorkbenchImportProps } from "@/components/workbench/WorkbenchShell";
import { MobileNavOverflow } from "@/components/workbench/MobileNavOverflow";
import {
  BookMarkedIcon,
  BookOpenIcon,
  LayersIcon,
  PenIcon,
  SettingsIcon,
} from "@/components/workbench/SidebarIcons";
import { SidebarSectionLabel } from "@/components/workbench/SidebarSectionLabel";
import { SidebarItem } from "./SidebarItem";

interface ViewportState {
  isMobile: boolean;
  isLandscape: boolean;
}

function useViewport(): ViewportState {
  const [viewport, setViewport] = useState<ViewportState>({
    isMobile: false,
    isLandscape: false,
  });

  useEffect(() => {
    const checkViewport = () => {
      const width = window.innerWidth;
      const height = window.innerHeight;
      setViewport({
        isMobile: width < 768,
        isLandscape: width > height,
      });
    };

    checkViewport();
    window.addEventListener("resize", checkViewport);
    window.addEventListener("orientationchange", () => {
      setTimeout(checkViewport, 100);
    });

    return () => {
      window.removeEventListener("resize", checkViewport);
    };
  }, []);

  return viewport;
}

export interface SidebarProps {
  collapsed: boolean;
  onCollapsedChange: (collapsed: boolean) => void;
  activePath?: string;
  bookId?: string | null;
  exportProps?: WorkbenchExportProps;
  importProps?: WorkbenchImportProps;
}

export function Sidebar({
  collapsed,
  onCollapsedChange,
  activePath,
  bookId,
  exportProps,
  importProps,
}: SidebarProps) {
  const [mobileOverflowOpen, setMobileOverflowOpen] = useState(false);
  const { isMobile, isLandscape } = useViewport();

  const isMobileLandscape = isMobile && isLandscape;
  const showBottomNav = isMobile && !isLandscape;
  const showExpanded = isMobileLandscape || !collapsed;

  const toggleCollapsed = useCallback(() => {
    onCollapsedChange(!collapsed);
  }, [collapsed, onCollapsedChange]);

  const bookHref = bookId ? `/books/${bookId}` : null;
  const structureHref = bookId ? `/books/${bookId}/structure` : null;
  const bibleHref = bookId ? `/books/${bookId}/bible` : null;
  const settingsHref = bookId ? `/books/${bookId}/settings` : null;

  const bookSubPage = Boolean(
    activePath?.includes("/structure") ||
      activePath?.includes("/outline") ||
      activePath?.includes("/bible") ||
      activePath?.includes("/world") ||
      activePath?.includes("/characters") ||
      activePath?.includes("/settings") ||
      activePath?.includes("/library")
  );

  const isBookshelfActive = activePath === "/" || activePath === "";
  const isWritingActive = activePath?.startsWith("/books/") && !bookSubPage;
  const hasTransfer = Boolean(exportProps && importProps);

  const navClassName = [
    "sidebar",
    collapsed ? "sidebar--collapsed" : "",
    showBottomNav ? "sidebar--mobile-bottom" : "",
    isMobileLandscape ? "sidebar--mobile-landscape" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <nav className={navClassName} aria-label="主导航" role="navigation">
      {!showBottomNav ? (
        <button
          type="button"
          className="sidebar__edge-toggle"
          onClick={toggleCollapsed}
          aria-label={collapsed ? "展开侧边栏" : "收起侧边栏"}
          aria-expanded={!collapsed}
          title={collapsed ? "展开侧边栏" : "收起侧边栏"}
        >
          {collapsed ? ">" : "<"}
        </button>
      ) : null}

      <div className="sidebar__section sidebar__section--workspace">
        <SidebarSectionLabel collapsed={!showExpanded}>工作区</SidebarSectionLabel>
        <SidebarItem
          icon={<BookOpenIcon />}
          label="书架"
          href="/"
          active={isBookshelfActive}
          collapsed={!showExpanded}
        />
      </div>

      {bookId ? (
        <div className="sidebar__section sidebar__section--book">
          <SidebarSectionLabel collapsed={!showExpanded}>本书</SidebarSectionLabel>
          <SidebarItem
            icon={<PenIcon />}
            label="写作"
            href={bookHref!}
            active={isWritingActive}
            collapsed={!showExpanded}
          />
          <SidebarItem
            icon={<LayersIcon />}
            label="结构"
            href={structureHref!}
            active={activePath?.includes("/structure") || activePath?.includes("/outline")}
            collapsed={!showExpanded}
          />
          <SidebarItem
            icon={<BookMarkedIcon />}
            label="设定"
            href={bibleHref!}
            active={
              activePath?.includes("/bible") ||
              activePath?.includes("/world") ||
              activePath?.includes("/characters")
            }
            collapsed={!showExpanded}
          />
        </div>
      ) : null}

      {bookId && !showBottomNav ? (
        <div className="sidebar__section sidebar__section--footer">
          {hasTransfer ? (
            <DataTransferMenu
              {...exportProps!}
              {...importProps!}
              compact
              collapsed={!showExpanded}
            />
          ) : null}
          <SidebarItem
            icon={<SettingsIcon />}
            label="设置"
            href={settingsHref!}
            active={activePath?.includes("/settings")}
            variant="system"
            collapsed={!showExpanded}
          />
        </div>
      ) : null}

      {bookId && showBottomNav ? (
        <MobileNavOverflow
          settingsHref={settingsHref!}
          activePath={activePath}
          exportProps={exportProps}
          importProps={importProps}
          open={mobileOverflowOpen}
          onOpenChange={setMobileOverflowOpen}
        />
      ) : null}
    </nav>
  );
}
