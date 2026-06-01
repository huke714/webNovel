"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { SiteBrand } from "@/components/SiteBrand";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useAuth } from "@/components/AuthProvider";
import { AuthCheckingPanel } from "@/components/AuthCheckingPanel";
import { AuthTimePanel } from "@/components/AuthTimePanel";

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user, initializing, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const rawNext = searchParams.get("next") || "/";
  const next = rawNext.startsWith("/") && !rawNext.startsWith("//") ? rawNext : "/";

  useEffect(() => {
    if (!initializing && user) router.replace(next);
  }, [initializing, next, router, user]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login({ email, password });
      router.replace(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "登录失败，请稍后重试");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-page auth-console-page auth-login-console">
      <div className="auth-console-bg" aria-hidden>
        <span className="auth-worldline-track auth-worldline-track--one" />
        <span className="auth-worldline-track auth-worldline-track--two" />
        <span className="auth-worldline-track auth-worldline-track--three" />
      </div>
      <div className="auth-neural-field" aria-hidden />
      <div className="auth-star-field" aria-hidden />
      <div className="auth-page-theme">
        <ThemeToggle compact />
      </div>
      <AuthTimePanel className="auth-time-panel--login" />
      {initializing ? (
        <AuthCheckingPanel />
      ) : (
        <section className="auth-card auth-console-card card">
          <div className="auth-console-card-aura" aria-hidden />
          <>
            <div className="auth-console-head">
              <SiteBrand />
              <span className="auth-console-chip">WORLD LINE α-01</span>
            </div>
            <p className="auth-kicker">AI CORE ONLINE</p>
            <h1>世界线编辑器</h1>
            <p className="auth-subtitle">校准身份密钥，接入时间流控制台。</p>
            <div className="auth-system-status" aria-label="系统状态">
              <span>AI CORE ONLINE</span>
              <span>时间同步中</span>
              <span>世界稳定度 98.2%</span>
            </div>
            <form className="auth-form" onSubmit={submit}>
              <label>
                <span>邮箱</span>
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
              </label>
              <label>
                <span>密码</span>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  required
                />
              </label>
              {error ? <p className="auth-error">{error}</p> : null}
              <button className={`btn btn-primary${loading ? " btn-busy" : ""}`} type="submit" disabled={loading}>
                <span className="btn-busy-label">{loading ? "同步时间流…" : "激活世界线"}</span>
              </button>
            </form>
            <p className="auth-switch">账号由邀请或管理员创建，请使用已有账号登录。</p>
          </>
        </section>
      )}
    </main>
  );
}

function LoginPageFallback() {
  return (
    <main className="auth-page auth-console-page auth-login-console">
      <div className="auth-console-bg" aria-hidden>
        <span className="auth-worldline-track auth-worldline-track--one" />
        <span className="auth-worldline-track auth-worldline-track--two" />
        <span className="auth-worldline-track auth-worldline-track--three" />
      </div>
      <div className="auth-neural-field" aria-hidden />
      <div className="auth-star-field" aria-hidden />
      <div className="auth-page-theme">
        <ThemeToggle compact />
      </div>
      <AuthTimePanel className="auth-time-panel--login" />
      <AuthCheckingPanel />
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<LoginPageFallback />}>
      <LoginForm />
    </Suspense>
  );
}
