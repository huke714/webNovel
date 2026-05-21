"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { AppTopBar } from "@/components/AppTopBar";
import { RequireAuth } from "@/components/RequireAuth";
import { useAuth } from "@/components/AuthProvider";

type Example = {
  id: string;
  content: string;
  scene_tags: string[];
  technique_annotation: string;
};

export default function TrainingAdminPage() {
  const { user } = useAuth();
  const [examples, setExamples] = useState<Example[]>([]);
  const [content, setContent] = useState("");
  const [annotation, setAnnotation] = useState("");

  const load = () => api.get<Example[]>("/admin/examples").then(setExamples);

  useEffect(() => {
    if (user) {
      load();
    }
  }, [user]);

  const addExample = async () => {
    await api.post("/admin/examples", {
      content,
      technique_annotation: annotation,
      scene_tags: ["打脸"],
      emotion_tags: ["爆发"],
    });
    setContent("");
    setAnnotation("");
    load();
  };

  const exportData = async () => {
    const ids = examples.map((e) => e.id);
    const res = await api.post<{ file_path: string }>("/admin/training/export", {
      dataset_name: "webnovel_export",
      fragment_ids: ids,
    });
    alert(`已导出: ${res.file_path}`);
  };

  return (
    <RequireAuth roles={["trainer", "admin"]} permissions={["training:manage"]}>
      <div className="app-page" style={{ maxWidth: 900 }}>
        <AppTopBar backHref="/dashboard" backLabel="← 书架" title="训练师后台" />

      <div className="card" style={{ marginBottom: "1.5rem" }}>
        <h2>添加示例片段</h2>
        <textarea
          rows={4}
          placeholder="优质网文片段"
          value={content}
          onChange={(e) => setContent(e.target.value)}
          style={{ width: "100%", marginTop: "0.75rem" }}
        />
        <input
          placeholder="技法解析"
          value={annotation}
          onChange={(e) => setAnnotation(e.target.value)}
          style={{ width: "100%", marginTop: "0.5rem" }}
        />
        <button className="btn btn-primary" style={{ marginTop: "0.75rem" }} onClick={addExample}>
          添加
        </button>
      </div>

      <button className="btn btn-ghost" onClick={exportData} style={{ marginBottom: "1rem" }}>
        导出 JSONL
      </button>

      <ul style={{ listStyle: "none" }}>
        {examples.map((ex) => (
          <li key={ex.id} className="card" style={{ marginBottom: "0.75rem" }}>
            <p style={{ fontSize: "0.85rem" }}>{ex.content.slice(0, 200)}…</p>
            <p style={{ color: "var(--muted)", fontSize: "0.8rem", marginTop: "0.25rem" }}>
              {ex.technique_annotation}
            </p>
          </li>
        ))}
      </ul>
      </div>
    </RequireAuth>
  );
}
