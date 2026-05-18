"use client";

import Link from "next/link";
import { AiHub } from "@/components/AiHub";

export default function AiSettingsPage() {
  return (
    <div style={{ maxWidth: 720, margin: "0 auto", padding: "2rem 1.5rem" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.5rem" }}>
        <div>
          <Link href="/dashboard" style={{ color: "var(--muted)", fontSize: "0.9rem" }}>
            ← 返回书架
          </Link>
          <h1 style={{ fontSize: "1.5rem", marginTop: "0.5rem" }}>AI 接入设置</h1>
        </div>
      </header>
      <AiHub />
    </div>
  );
}
