"use client";

import type { ReactNode } from "react";

export type IconRailPane = "health" | "foreshadow" | "context" | "narrative";

type Props = {
  activePane: IconRailPane | null;
  healthBadge?: number;
  blockingBadge?: number;
  foreshadowCount?: number;
  checking?: boolean;
  onOpen: (pane: IconRailPane) => void;
  zenMode?: boolean;
};

function RailButton({
  label,
  active,
  badge,
  danger,
  onClick,
  children,
}: {
  label: string;
  active?: boolean;
  badge?: number;
  danger?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      className={`icon-rail__btn${active ? " icon-rail__btn--active" : ""}`}
      onClick={onClick}
      aria-label={label}
      title={label}
    >
      {children}
      {badge != null && badge > 0 ? (
        <span className={`icon-rail__badge${danger ? " icon-rail__badge--danger" : ""}`}>{badge > 99 ? "99+" : badge}</span>
      ) : null}
    </button>
  );
}

function HealthIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
      <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
      <path d="m9 12 2 2 4-4" />
    </svg>
  );
}

function BranchIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
      <line x1="6" x2="6" y1="3" y2="15" />
      <circle cx="18" cy="6" r="3" />
      <circle cx="6" cy="18" r="3" />
      <path d="M18 9a9 9 0 0 1-9 9" />
    </svg>
  );
}

function ContextIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <path d="M14 2v6h6M16 13H8M16 17H8M10 9H8" />
    </svg>
  );
}

function CpuIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden>
      <rect x="4" y="4" width="16" height="16" rx="2" />
      <rect x="9" y="9" width="6" height="6" />
    </svg>
  );
}

/** Right-edge icon rail for writing workbench auxiliary panes. */
export function IconRail({
  activePane,
  healthBadge = 0,
  blockingBadge = 0,
  foreshadowCount = 0,
  checking,
  onOpen,
  zenMode,
}: Props) {
  if (zenMode) return null;

  return (
    <aside className="icon-rail" aria-label="写作辅助面板">
      <RailButton
        label={checking ? "正在检查章节健康度" : "章节健康度"}
        active={activePane === "health"}
        badge={healthBadge}
        danger={blockingBadge > 0}
        onClick={() => onOpen("health")}
      >
        <HealthIcon />
      </RailButton>
      <RailButton
        label="伏笔线索"
        active={activePane === "foreshadow"}
        badge={foreshadowCount}
        onClick={() => onOpen("foreshadow")}
      >
        <BranchIcon />
      </RailButton>
      <RailButton label="本章上下文" active={activePane === "context"} onClick={() => onOpen("context")}>
        <ContextIcon />
      </RailButton>
      <RailButton label="叙事引擎（高级）" active={activePane === "narrative"} onClick={() => onOpen("narrative")}>
        <CpuIcon />
      </RailButton>
    </aside>
  );
}
