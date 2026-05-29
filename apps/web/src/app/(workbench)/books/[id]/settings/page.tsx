"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { useBookWorkspace } from "@/lib/useBookWorkspace";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { AiKeyConfig } from "@/components/AiKeyConfig";
import { AiRolesConfig } from "@/components/AiRolesConfig";
import { NarrativeLogicPanel } from "@/components/NarrativeLogicPanel";
import { WorkbenchShell } from "@/components/workbench/WorkbenchShell";
import { PRODUCT_ROADMAP } from "@/lib/roadmap";

export default function BookSettingsPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const { book, loading, refreshAll } = useBookWorkspace(id, Boolean(user));
  const action = useActionFeedback();
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [styleSample, setStyleSample] = useState("");
  const busy = action.status?.phase === "loading";

  const bootstrapStyle = async () => {
    if (!styleSample.trim()) {
      action.setStatus({ phase: "error", message: "请先粘贴样例片段" });
      return;
    }
    await action.run(
      "正在提取文风...",
      async () => {
        await api.post(`/books/${id}/style/bootstrap`, { fragments: [styleSample.trim()] });
      },
      "文风设定已保存"
    );
  };

  const deleteBook = async () => {
    if (!book || !confirm(`确定删除《${book.title}》？此操作不可恢复。`)) return;
    const ok = await action.run(
      "正在删除书籍...",
      async () => {
        await api.delete(`/books/${id}`);
      },
      "书籍已删除"
    );
    if (ok) router.push("/");
  };

  if (loading || !book) {
    return (
      <WorkbenchShell bookId={id}>
        <p style={{ padding: "2rem", color: "var(--muted)" }}>加载设置...</p>
      </WorkbenchShell>
    );
  }

  return (
    <WorkbenchShell bookId={id} bookTitle={book.title}>
      <div className="workbench-page settings-page">
        <header className="workbench-page-header">
          <p className="panel-kicker">设置</p>
          <h1>{book.title}</h1>
          <p>AI 连接、文风与高级选项。主创作请使用写作台与命令面板 (⌘K)。</p>
        </header>
        <ActionStatusBar status={action.status} onDismiss={action.clear} />

        <section className="card settings-section">
          <p className="panel-kicker">AI 连接</p>
          <h2 className="panel-title">模型密钥</h2>
          <AiKeyConfig embedded onSaved={() => void refreshAll()} />
        </section>

        <section className="card settings-section">
          <p className="panel-kicker">书籍偏好</p>
          <h2 className="panel-title">文风设定</h2>
          <textarea
            rows={4}
            value={styleSample}
            onChange={(e) => setStyleSample(e.target.value)}
            placeholder="粘贴一段你喜欢的网文片段…"
            disabled={busy}
          />
          <BusyButton className="btn btn-primary" disabled={busy} onClick={bootstrapStyle}>
            提取个人文风
          </BusyButton>
        </section>

        <section className="card settings-section">
          <button
            type="button"
            className="btn btn-ghost settings-advanced-toggle"
            aria-expanded={advancedOpen}
            onClick={() => setAdvancedOpen((v) => !v)}
          >
            {advancedOpen ? "收起高级选项" : "展开高级选项"}
          </button>
          {advancedOpen ? (
            <div className="settings-advanced">
              <h3 className="panel-title">模型角色</h3>
              <AiRolesConfig embedded onSaved={() => void refreshAll()} />
              <h3 className="panel-title">叙事逻辑研究</h3>
              <NarrativeLogicPanel bookId={id} />
              {!PRODUCT_ROADMAP.workspaceCollaboration ? (
                <p className="panel-subtitle">协作空间、爽点热力图等能力将在后续版本开放。</p>
              ) : null}
            </div>
          ) : null}
        </section>

        <section className="card settings-section danger-zone">
          <h2 className="panel-title">删除作品</h2>
          <BusyButton className="btn btn-ghost btn-danger" disabled={busy} onClick={deleteBook}>
            删除这本书
          </BusyButton>
        </section>
      </div>
    </WorkbenchShell>
  );
}
