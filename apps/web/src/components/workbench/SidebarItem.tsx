"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export interface SidebarItemProps {
  /** Icon element (SVG) */
  icon: React.ReactNode;
  /** Display label */
  label: string;
  /** Navigation href */
  href?: string;
  /** Click handler (for actions like opening AI pane) */
  onClick?: () => void;
  /** Whether this item is active */
  active?: boolean;
  /** Whether sidebar is collapsed */
  collapsed: boolean;
  /** Whether item is in secondary section */
  secondary?: boolean;
}

export function SidebarItem({
  icon,
  label,
  href,
  onClick,
  active,
  collapsed = false,
  secondary = false,
}: SidebarItemProps) {
  const pathname = usePathname();

  // Determine if this item is active based on path matching
  const isActive = active ?? (href ? pathname === href || pathname.startsWith(href + "/") : false);

  const className = `sidebar-item${isActive ? " sidebar-item--active" : ""}${
    secondary ? " sidebar-item--secondary" : ""
  }`;

  // Render as button if onClick is provided
  if (onClick) {
    return (
      <button
        type="button"
        className={className}
        onClick={onClick}
        title={collapsed ? label : undefined}
        aria-label={label}
      >
        <span className="sidebar-item__icon" aria-hidden>
          {icon}
        </span>
        {!collapsed && <span className="sidebar-item__label">{label}</span>}
      </button>
    );
  }

  // Render as link if href is provided
  if (href) {
    return (
      <Link
        href={href}
        className={className}
        title={collapsed ? label : undefined}
        aria-current={isActive ? "page" : undefined}
      >
        <span className="sidebar-item__icon" aria-hidden>
          {icon}
        </span>
        {!collapsed && <span className="sidebar-item__label">{label}</span>}
      </Link>
    );
  }

  // Fallback: just render as a div (shouldn't happen but TypeScript safety)
  return (
    <div className={className} title={collapsed ? label : undefined}>
      <span className="sidebar-item__icon" aria-hidden>
        {icon}
      </span>
      {!collapsed && <span className="sidebar-item__label">{label}</span>}
    </div>
  );
}
