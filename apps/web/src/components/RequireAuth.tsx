"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";
import { roleLabel } from "@/lib/auth";
import { useAuth } from "@/components/AuthProvider";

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
    if (initializing || user) return;
    const qs = searchParams.toString();
    const next = encodeURIComponent(`${pathname}${qs ? `?${qs}` : ""}`);
    router.replace(`/login?next=${next}`);
  }, [initializing, pathname, router, searchParams, user]);

  if (initializing || !user) {
    return (
      <div className="app-page auth-gate">
        <div className="spinner" aria-hidden />
        <p>正在校验登录状态…</p>
      </div>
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
          <Link href="/dashboard" className="btn btn-primary">
            返回工作台
          </Link>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
