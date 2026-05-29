"use client";

import { useState, useCallback, useEffect } from "react";
import { ExportMenu } from "@/components/shared/ExportMenu";
import type { WorkbenchExportProps } from "@/components/workbench/WorkbenchShell";
import { SidebarItem } from "./SidebarItem";

// ============================================================================
// Icon Components (inline SVG to avoid external dependencies)
// ============================================================================

function BookOpenIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" />
      <path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" />
    </svg>
  );
}

function PenIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z" />
      <path d="m15 5 4 4" />
    </svg>
  );
}

function ListIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <line x1="8" x2="21" y1="6" y2="6" />
      <line x1="8" x2="21" y1="12" y2="12" />
      <line x1="8" x2="21" y1="18" y2="18" />
      <line x1="3" x2="3.01" y1="6" y2="6" />
      <line x1="3" x2="3.01" y1="12" y2="12" />
      <line x1="3" x2="3.01" y1="18" y2="18" />
    </svg>
  );
}

function GlobeIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="10" />
      <path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20" />
      <path d="M2 12h20" />
    </svg>
  );
}

function UsersIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  );
}

function LayersIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="m12.83 2.18 8 4.5a1 1 0 0 1 0 1.74l-8 4.5a1 1 0 0 1-1 0l-8-4.5a1 1 0 0 1 0-1.74l8-4.5a1 1 0 0 1 1 0z" />
      <path d="m3.3 10.5 8.7 4.86a1 1 0 0 0 1 0l8.7-4.86" />
      <path d="M12 22V12" />
    </svg>
  );
}

function BookMarkedIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20" />
    </svg>
  );
}

function SettingsIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

function ChevronDownIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="m6 9 6 6 6-6" />
    </svg>
  );
}

// ============================================================================
// Viewport Detection Hook
// ============================================================================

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
    // Check viewport on mount and on resize
    const checkViewport = () => {
      const width = window.innerWidth;
      const height = window.innerHeight;
      const isMobile = width < 768;
      const isLandscape = width > height;

      setViewport({ isMobile, isLandscape });
    };

    // Initial check
    checkViewport();

    // Listen for resize events
    window.addEventListener("resize", checkViewport);

    // Listen for orientation change events (more reliable on mobile)
    window.addEventListener("orientationchange", () => {
      // Delay to allow orientation change to complete
      setTimeout(checkViewport, 100);
    });

    return () => {
      window.removeEventListener("resize", checkViewport);
    };
  }, []);

  return viewport;
}

// ============================================================================
// Sidebar Component
// ============================================================================

export interface SidebarProps {
  /** Whether sidebar is collapsed */
  collapsed: boolean;
  /** Callback when collapsed state changes */
  onCollapsedChange: (collapsed: boolean) => void;
  /** Current active path for highlighting */
  activePath?: string;
  /** Current book ID for context-aware navigation */
  bookId?: string | null;
  exportProps?: WorkbenchExportProps;
}

export function Sidebar({
  collapsed,
  onCollapsedChange,
  activePath,
  bookId,
  exportProps,
}: SidebarProps) {
  // Track hover state for expand-on-hover behavior
  const [isHovered, setIsHovered] = useState(false);
  // Track secondary section expansion
  const [secondaryExpanded, setSecondaryExpanded] = useState(false);

  // Detect mobile viewport and landscape orientation
  const { isMobile, isLandscape } = useViewport();

  // On mobile landscape, show expanded sidebar (desktop mode)
  // On mobile portrait, show bottom navigation
  const isMobileLandscape = isMobile && isLandscape;
  const showBottomNav = isMobile && !isLandscape;

  // When collapsed, show expanded state on hover (desktop only)
  // On mobile landscape, always show expanded sidebar
  const showExpanded = isMobileLandscape || !collapsed || isHovered;

  // Handle hover for collapsed sidebar (desktop only)
  const handleMouseEnter = useCallback(() => {
    if (collapsed && !isMobile) {
      setIsHovered(true);
    }
  }, [collapsed, isMobile]);

  const handleMouseLeave = useCallback(() => {
    setIsHovered(false);
  }, []);

  // Build book-specific URLs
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

  // Determine active states
  const isBookshelfActive = activePath === "/" || activePath === "";
  const isWritingActive = activePath?.startsWith("/books/") && !bookSubPage;

  // Build CSS classes
  const navClassName = [
    "sidebar",
    collapsed ? "sidebar--collapsed" : "",
    isHovered ? "sidebar--hovered" : "",
    showBottomNav ? "sidebar--mobile-bottom" : "",
    isMobileLandscape ? "sidebar--mobile-landscape" : "",
  ].filter(Boolean).join(" ");

  return (
    <nav
      className={navClassName}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      aria-label="主导航"
      role="navigation"
    >
      {/* Primary Navigation */}
      <div className="sidebar__section">
        <SidebarItem
          icon={<BookOpenIcon />}
          label="书架"
          href="/"
          active={isBookshelfActive}
          collapsed={!showExpanded}
        />

        {bookId && (
          <>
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
          </>
        )}
      </div>

      {/* Secondary Navigation (collapsible) - hidden on mobile portrait */}
      {bookId && !showBottomNav && (
        <div className="sidebar__section sidebar__section--secondary">
          {/* Secondary section toggle */}
          <button
            type="button"
            className="sidebar__section-toggle"
            onClick={() => setSecondaryExpanded(!secondaryExpanded)}
            aria-expanded={secondaryExpanded}
            aria-label={secondaryExpanded ? "收起更多功能" : "展开更多功能"}
          >
            <span className="sidebar__section-toggle-icon">
              <ChevronDownIcon />
            </span>
            {!showExpanded && (
              <span className="sidebar__section-toggle-label">更多</span>
            )}
          </button>

          {/* Secondary items - always visible when not collapsed, toggleable when expanded */}
          {(showExpanded || secondaryExpanded) && (
            <div className={`sidebar__secondary-items${secondaryExpanded ? " sidebar__secondary-items--expanded" : ""}`}>
              {exportProps ? (
                <div className="sidebar-export-wrap">
                  <ExportMenu {...exportProps} compact />
                </div>
              ) : null}
              <SidebarItem
                icon={<SettingsIcon />}
                label="设置"
                href={settingsHref!}
                active={activePath?.includes("/settings")}
                secondary
                collapsed={!showExpanded}
              />
              {!showExpanded ? (
                <p className="sidebar__hint">写作页右侧图标打开健康度与伏笔；⌘K 打开全部命令</p>
              ) : (
                <p className="sidebar__hint">AI 辅助入口已移至写作台右侧图标栏与命令面板</p>
              )}
            </div>
          )}
        </div>
      )}
    </nav>
  );
}
