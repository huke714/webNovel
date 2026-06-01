"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

export interface SidebarItemProps {
  icon: ReactNode;
  label: string;
  href?: string;
  onClick?: () => void;
  active?: boolean;
  collapsed: boolean;
  variant?: "primary" | "system";
  chevron?: ReactNode;
}

export function SidebarItem({
  icon,
  label,
  href,
  onClick,
  active,
  collapsed = false,
  variant = "primary",
  chevron,
}: SidebarItemProps) {
  const pathname = usePathname();
  const isActive = active ?? (href ? pathname === href || pathname.startsWith(href + "/") : false);

  const className = [
    "sidebar-item",
    isActive ? "sidebar-item--active" : "",
    variant === "system" ? "sidebar-item--system" : "",
  ]
    .filter(Boolean)
    .join(" ");

  const content = (
    <>
      <span className="sidebar-item__icon" aria-hidden>
        {icon}
      </span>
      {!collapsed ? (
        <>
          <span className="sidebar-item__label">{label}</span>
          {chevron ? <span className="sidebar-item__chevron-wrap">{chevron}</span> : null}
        </>
      ) : null}
    </>
  );

  if (onClick) {
    return (
      <button
        type="button"
        className={className}
        onClick={onClick}
        title={collapsed ? label : undefined}
        aria-label={label}
      >
        {content}
      </button>
    );
  }

  if (href) {
    return (
      <Link
        href={href}
        className={className}
        title={collapsed ? label : undefined}
        aria-current={isActive ? "page" : undefined}
      >
        {content}
      </Link>
    );
  }

  return (
    <div className={className} title={collapsed ? label : undefined}>
      {content}
    </div>
  );
}
