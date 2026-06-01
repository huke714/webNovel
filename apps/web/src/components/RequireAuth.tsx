"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";
import { roleLabel } from "@/lib/auth";
import { useAuth } from "@/components/AuthProvider";
import { AuthCheckingPanel } from "@/components/AuthCheckingPanel";
import { AuthTimePanel } from "@/components/AuthTimePanel";

type Props = {
  children: React.ReactNode;
  roles?: string[];
  permissions?: string[];
};

export function RequireAuth({ children, roles, permissions = [] }: Props) {
  const { user, initializing, hasRole, hasPermission } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  useEffect(() => {
    if (user) return;
    const qs = searchParams.toString();
    const next = encodeURIComponent(`${pathname}${qs ? `?${qs}` : ""}`);
    const loginHref = `/login?next=${next}`;

    router.prefetch(loginHref);
    if (!initializing) router.replace(loginHref);
  }, [initializing, pathname, router, searchParams, user]);

  if (initializing || !user) {
    return (
      <main className="auth-page auth-console-page auth-gate-console">
        <div className="auth-console-bg" aria-hidden>
          <span className="auth-worldline-track auth-worldline-track--one" />
          <span className="auth-worldline-track auth-worldline-track--two" />
          <span className="auth-worldline-track auth-worldline-track--three" />
        </div>
        <div className="auth-neural-field" aria-hidden />
        <div className="auth-star-field" aria-hidden />
        <AuthTimePanel />
        <AuthCheckingPanel className="auth-gate-status" />
      </main>
    );
  }

  const allowedByRole = hasRole(roles);
  const allowedByPermission = permissions.every((permission) => hasPermission(permission));
  if (!allowedByRole || !allowedByPermission) {
    return (
      <div className="app-page auth-denied">
        <div className="card auth-denied-card">
          <p className="auth-kicker">权限不足</p>
          <h1>当前账号无法访问此页面</h1>
          <p>
            你当前身份为「{roleLabel(user.role)}」。访问该页面需要{" "}
            {roles?.length ? roles.map(roleLabel).join(" / ") : "更高权限"}。
          </p>
          <Link href="/" className="btn btn-primary">
            返回工作台
          </Link>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
