"use client";

import type { ReactNode } from "react";

/** 超过该数量时使用可滚动面板，避免列表过长撑破布局 */
export const COMPACT_LIST_THRESHOLD = 5;

export function isCompactList(count: number, threshold = COMPACT_LIST_THRESHOLD) {
  return count > threshold;
}

type PanelProps = {
  children: ReactNode;
  compact: boolean;
  className?: string;
  maxHeight?: string;
  role?: string;
  "aria-label"?: string;
};

/** 列表较短时原样渲染；过长时包一层带滚动的面板 */
export function CompactScrollPanel({
  children,
  compact,
  className = "",
  maxHeight,
  role,
  "aria-label": ariaLabel,
}: PanelProps) {
  if (!compact) {
    return <>{children}</>;
  }
  return (
    <div
      className={`ui-scroll-panel ui-scroll compact-list-scroll ${className}`.trim()}
      style={maxHeight ? { maxHeight } : undefined}
      role={role}
      aria-label={ariaLabel}
    >
      {children}
    </div>
  );
}
