import type { ReactNode } from "react";
import Link from "next/link";
import { SiteBrand } from "@/components/SiteBrand";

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
      {actions ? <div className="app-topbar-actions">{actions}</div> : null}
    </header>
  );
}
