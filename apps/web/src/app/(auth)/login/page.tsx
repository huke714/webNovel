"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { SiteBrand } from "@/components/SiteBrand";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useAuth } from "@/components/AuthProvider";

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const rawNext = searchParams.get("next") || "/";
  const next = rawNext.startsWith("/") && !rawNext.startsWith("//") ? rawNext : "/";

  useEffect(() => {
    if (user) router.replace(next);
  }, [next, router, user]);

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
    <main className="auth-page">
      <div className="auth-page-theme">
        <ThemeToggle compact />
      </div>
      <section className="auth-card card">
        <SiteBrand />
        <p className="auth-kicker">欢迎回来</p>
        <h1>登录世界线编辑器</h1>
        <p className="auth-subtitle">继续管理你的书架、章节卡、世界观和 AI 创作配置。</p>
        <form className="auth-form" onSubmit={submit}>
          <label>
            邮箱
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
          </label>
          <label>
            密码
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
            <span className="btn-busy-label">{loading ? "登录中…" : "登录"}</span>
          </button>
        </form>
        <p className="auth-switch">账号由邀请或管理员创建，请使用已有账号登录。</p>
      </section>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="auth-page">加载中…</div>}>
      <LoginForm />
    </Suspense>
  );
}
