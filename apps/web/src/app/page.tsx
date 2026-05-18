import Link from "next/link";

export default function Home() {
  return (
    <main style={{ maxWidth: 720, margin: "4rem auto", padding: "0 1.5rem", textAlign: "center" }}>
      <h1 style={{ fontSize: "2rem", marginBottom: "0.5rem", color: "var(--accent)" }}>
        AI网文小说生成器
      </h1>
      <p style={{ color: "var(--muted)", marginBottom: "2rem" }}>
        先学会写好文，再辅助创作 — 设定、大纲、生成、润色、记忆与进化
      </p>
      <div style={{ display: "flex", gap: "1rem", justifyContent: "center", flexWrap: "wrap" }}>
        <Link href="/dashboard" className="btn btn-primary">
          进入工作台
        </Link>
        <Link href="/settings/ai" className="btn btn-ghost">
          AI 接入设置
        </Link>
      </div>
    </main>
  );
}
