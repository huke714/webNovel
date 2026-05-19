"use client";

import Link from "next/link";
import { AiHub } from "@/components/AiHub";

export default function AiSettingsPage() {
  return (
    <div className="ai-settings-page">
      <header className="ai-settings-header">
        <Link href="/dashboard" className="ai-settings-back">
          ← 返回书架
        </Link>
        <h1>AI 接入设置</h1>
        <p style={{ margin: "0.35rem 0 0", fontSize: "0.88rem", color: "var(--muted)" }}>
          配置模型密钥、指定主创作与评审 AI，并测试连接
        </p>
      </header>
      <AiHub />
    </div>
  );
}
