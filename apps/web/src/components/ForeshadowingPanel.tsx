"use client";

import { useMemo, useState } from "react";
import type { Chapter, Foreshadowing, ForeshadowingCreate, ForeshadowingUpdate } from "@webnovel/shared";
import { api } from "@/lib/api";
import { BusyButton } from "@/components/ActionStatus";
import { useConfirm } from "@/components/ConfirmProvider";

const STATUS_OPTIONS = [
  { value: "open", label: "未回收" },
  { value: "resolved", label: "已回收" },
];

const IMPORTANCE_OPTIONS = [
  { value: "high", label: "高" },
  { value: "medium", label: "中" },
  { value: "low", label: "低" },
];

type Props = {
  bookId: string;
  chapters: Chapter[];
  foreshadowings: Foreshadowing[];
  onChanged: () => void | Promise<void>;
  disabled?: boolean;
};

type FormState = {
  description: string;
  status: string;
  importance: string;
  planted_chapter_id: string;
};

const emptyForm = (): FormState => ({
  description: "",
  status: "open",
  importance: "medium",
  planted_chapter_id: "",
});

export function ForeshadowingPanel({ bookId, chapters, foreshadowings, onChanged, disabled }: Props) {
  const confirm = useConfirm();
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<FormState>(emptyForm);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const filtered = useMemo(() => {
    if (!statusFilter) return foreshadowings;
    return foreshadowings.filter((f) => f.status === statusFilter);
  }, [foreshadowings, statusFilter]);

  const chapterOptions = useMemo(
    () => [...chapters].sort((a, b) => a.order_index - b.order_index),
    [chapters]
  );

  const startCreate = () => {
    setEditingId(null);
    setForm(emptyForm());
    setMessage("");
  };

  const startEdit = (f: Foreshadowing) => {
    setEditingId(f.id);
    setForm({
      description: f.description,
      status: f.status,
      importance: f.importance,
      planted_chapter_id: f.planted_chapter_id || "",
    });
    setMessage("");
  };

  const submit = async () => {
    const description = form.description.trim();
    if (!description) {
      setMessage("请填写伏笔描述");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const planted = form.planted_chapter_id || null;
      if (editingId) {
        const body: ForeshadowingUpdate = {
          description,
          status: form.status,
          importance: form.importance,
          planted_chapter_id: planted,
        };
        if (form.status === "resolved" && !foreshadowings.find((f) => f.id === editingId)?.resolved_chapter_id) {
          body.resolved_chapter_id = planted;
        }
        await api.patch<Foreshadowing>(`/books/${bookId}/foreshadowing/${editingId}`, body);
        setMessage("伏笔已更新");
      } else {
        const body: ForeshadowingCreate = {
          description,
          status: form.status,
          importance: form.importance,
          planted_chapter_id: planted,
        };
        await api.post<Foreshadowing>(`/books/${bookId}/foreshadowing`, body);
        setMessage("伏笔已创建");
      }
      setEditingId(null);
      setForm(emptyForm());
      await onChanged();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "保存失败");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: string) => {
    if (
      !(await confirm({
        title: "删除伏笔",
        message: "确定删除该伏笔？不可恢复。",
        confirmText: "删除伏笔",
        tone: "danger",
      }))
    ) return;
    setBusy(true);
    setMessage("");
    try {
      await api.delete(`/books/${bookId}/foreshadowing/${id}`);
      if (editingId === id) {
        setEditingId(null);
        setForm(emptyForm());
      }
      setMessage("已删除");
      await onChanged();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "删除失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" style={{ display: "grid", gap: "1rem" }}>
      <div>
        <h3 className="panel-title">伏笔管理</h3>
        <p className="panel-subtitle" style={{ marginBottom: 0 }}>
          手动维护全书伏笔；写作时可勾选「本章必选回收」传给生成接口。
        </p>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
        <label className="inline-field" style={{ margin: 0 }}>
          状态筛选
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            disabled={disabled || busy}
            style={{ marginLeft: "0.35rem" }}
          >
            <option value="">全部</option>
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
        <BusyButton className="btn btn-primary" disabled={disabled || busy} onClick={startCreate}>
          新建伏笔
        </BusyButton>
      </div>

      <section
        className="card"
        style={{ padding: "0.85rem", display: "grid", gap: "0.65rem", background: "var(--bg)" }}
      >
        <strong style={{ fontSize: "0.88rem" }}>{editingId ? "编辑伏笔" : "新建伏笔"}</strong>
        <label className="field-label">
          描述
          <textarea
            rows={3}
            value={form.description}
            onChange={(e) => setForm((prev) => ({ ...prev, description: e.target.value }))}
            disabled={disabled || busy}
            style={{ width: "100%", marginTop: "0.25rem" }}
          />
        </label>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: "0.65rem" }}>
          <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
            状态
            <select
              value={form.status}
              onChange={(e) => setForm((prev) => ({ ...prev, status: e.target.value }))}
              disabled={disabled || busy}
              style={{ width: "100%", marginTop: "0.25rem" }}
            >
              {STATUS_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
          <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
            重要度
            <select
              value={form.importance}
              onChange={(e) => setForm((prev) => ({ ...prev, importance: e.target.value }))}
              disabled={disabled || busy}
              style={{ width: "100%", marginTop: "0.25rem" }}
            >
              {IMPORTANCE_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
          <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
            埋设章节
            <select
              value={form.planted_chapter_id}
              onChange={(e) => setForm((prev) => ({ ...prev, planted_chapter_id: e.target.value }))}
              disabled={disabled || busy}
              style={{ width: "100%", marginTop: "0.25rem" }}
            >
              <option value="">（未指定）</option>
              {chapterOptions.map((ch) => (
                <option key={ch.id} value={ch.id}>
                  第{ch.order_index}章 {ch.title || "未命名"}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <BusyButton className="btn btn-primary" busy={busy} disabled={disabled} onClick={() => void submit()}>
            {editingId ? "保存修改" : "创建"}
          </BusyButton>
          {editingId ? (
            <button type="button" className="btn btn-ghost" disabled={busy} onClick={startCreate}>
              取消编辑
            </button>
          ) : null}
        </div>
        {message ? (
          <p style={{ fontSize: "0.82rem", color: message.includes("失败") ? "var(--danger)" : "var(--success)" }}>
            {message}
          </p>
        ) : null}
      </section>

      <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {filtered.length === 0 ? (
          <li style={{ color: "var(--muted)", fontSize: "0.88rem" }}>暂无伏笔记录。</li>
        ) : (
          filtered.map((f) => (
            <li
              key={f.id}
              style={{
                padding: "0.65rem 0",
                borderBottom: "1px solid var(--border)",
                display: "grid",
                gap: "0.35rem",
              }}
            >
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "baseline" }}>
                <span style={{ color: f.status === "open" ? "var(--warn)" : "var(--success)", fontSize: "0.78rem" }}>
                  [{f.status === "open" ? "未回收" : "已回收"}]
                </span>
                <span style={{ flex: 1, minWidth: 200 }}>{f.description}</span>
                <span style={{ color: "var(--muted)", fontSize: "0.78rem" }}>{f.importance}</span>
              </div>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button type="button" className="btn btn-ghost btn-sm" disabled={disabled || busy} onClick={() => startEdit(f)}>
                  编辑
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ color: "var(--danger)" }}
                  disabled={disabled || busy}
                  onClick={() => void remove(f.id)}
                >
                  删除
                </button>
              </div>
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
