"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { SiteBrand } from "@/components/SiteBrand";
import { roleLabel } from "@/lib/auth";
import { useAuth } from "@/components/AuthProvider";

type Props = {
  title?: ReactNode;
  backHref?: string;
  backLabel?: string;
  actions?: ReactNode;
  children?: ReactNode;
  sticky?: boolean;
  className?: string;
};

export function AppTopBar({
  title,
  backHref,
  backLabel = "← 返回",
  actions,
  children,
  sticky = false,
  className = "",
}: Props) {
  const { user, logout } = useAuth();

  return (
    <header className={`app-topbar${sticky ? " app-topbar--sticky" : ""} ${className}`.trim()}>
      <div className="app-topbar-start">
        <SiteBrand compact />
        {backHref ? (
          <Link href={backHref} className="app-topbar-back">
            {backLabel}
          </Link>
        ) : null}
        {title ? <h1 className="app-topbar-title">{title}</h1> : null}
      </div>
      {children ? <div className="app-topbar-center">{children}</div> : null}
      {actions || user ? (
        <div className="app-topbar-actions">
          {actions}
          {user ? (
            <div className="app-user-menu" title={user.email}>
              <span className="app-user-avatar" aria-hidden>
                {(user.display_name || user.email).slice(0, 1).toUpperCase()}
              </span>
              <span className="app-user-meta">
                <span className="app-user-name">{user.display_name || user.email}</span>
                <span className="app-user-role">{roleLabel(user.role)}</span>
              </span>
              <button className="btn btn-ghost app-user-logout" type="button" onClick={() => void logout()}>
                退出
              </button>
            </div>
          ) : null}
        </div>
      ) : null}
    </header>
  );
}
