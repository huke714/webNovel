"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { SiteBrand } from "@/components/SiteBrand";
import { useAuth } from "@/components/AuthProvider";

function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user, register } = useAuth();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const rawNext = searchParams.get("next") || "/dashboard";
  const next = rawNext.startsWith("/") && !rawNext.startsWith("//") ? rawNext : "/dashboard";

  useEffect(() => {
    if (user) router.replace(next);
  }, [next, router, user]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("两次输入的密码不一致");
      return;
    }
    setLoading(true);
    try {
      await register({ email, password, display_name: displayName });
      router.replace(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "注册失败，请稍后重试");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-page">
      <section className="auth-card card">
        <SiteBrand />
        <p className="auth-kicker">创建账号</p>
        <h1>开启你的长篇创作工作台</h1>
        <p className="auth-subtitle">注册后即可保存书籍、章节、AI 配置和训练数据。</p>
        <form className="auth-form" onSubmit={submit}>
          <label>
            昵称
            <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} autoComplete="name" />
          </label>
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
              autoComplete="new-password"
              minLength={8}
              required
            />
          </label>
          <label>
            确认密码
            <input
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              autoComplete="new-password"
              minLength={8}
              required
            />
          </label>
          {error ? <p className="auth-error">{error}</p> : null}
          <button className={`btn btn-primary${loading ? " btn-busy" : ""}`} type="submit" disabled={loading}>
            <span className="btn-busy-label">{loading ? "注册中…" : "注册并进入"}</span>
          </button>
        </form>
        <p className="auth-switch">
          已有账号？ <Link href={`/login?next=${encodeURIComponent(next)}`}>去登录</Link>
        </p>
      </section>
    </main>
  );
}

export default function RegisterPage() {
  return (
    <Suspense fallback={<div className="auth-page">加载中…</div>}>
      <RegisterForm />
    </Suspense>
  );
}
