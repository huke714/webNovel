"use client";

import Link from "next/link";
import { AppTopBar } from "@/components/AppTopBar";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Book, BookRuleAnalyticsOut, Chapter, Foreshadowing, NovelConfig } from "@webnovel/shared";
import { api } from "@/lib/api";
import { ChapterEditor } from "@/components/ChapterEditor";
import { AiHub } from "@/components/AiHub";
import { NarrativeLogicPanel } from "@/components/NarrativeLogicPanel";
import { BookExportPanel } from "@/components/BookExportPanel";
import { ChapterNavigator } from "@/components/ChapterNavigator";
import { OutlineCatalogEditor } from "@/components/OutlineCatalogEditor";
import { OutlinePlanPanel, type OutlinePlan } from "@/components/OutlinePlanPanel";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { CharacterGraphPanel } from "@/components/CharacterGraphPanel";
import { NarrativeStatePanel } from "@/components/NarrativeStatePanel";
import { RequireAuth } from "@/components/RequireAuth";
import { useAuth } from "@/components/AuthProvider";

type Tab = "ai" | "write" | "outline" | "world" | "characters" | "narrative" | "foreshadowing" | "settings";

const TAB_KEYS: Tab[] = ["ai", "write", "outline", "world", "characters", "narrative", "foreshadowing", "settings"];
const PACE_CATEGORY_LABEL: Record<string, string> = {
  empty_content: "空正文",
  missing_progress: "缺少推进",
  missing_conflict: "缺少冲突",
  weak_hook: "钩子偏弱",
  low_shuangdian_density: "爽点偏低",
  low_dialogue_ratio: "对话偏低",
  environment_overflow: "环境描写过多",
  inner_monologue_overflow: "心理描写过多",
  emotional_flatline: "情绪空转",
  forbidden_hit: "命中禁用项",
  missing_twist: "缺少反转",
  missing_stage_climax: "缺少阶段高潮",
  missing_cycle_shuangdian: "周期爽点不足",
};

export default function BookWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { user, hasPermission } = useAuth();
  const [book, setBook] = useState<Book | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [foreshadowings, setForeshadowings] = useState<Foreshadowing[]>([]);
  const [activeChapter, setActiveChapter] = useState<Chapter | null>(null);
  const [tab, setTab] = useState<Tab>("write");
  const [outlineChapterCount, setOutlineChapterCount] = useState(30);
  const [outlineFeedback, setOutlineFeedback] = useState("");
  const action = useActionFeedback();
  const [activeBtn, setActiveBtn] = useState<string | null>(null);
  const [chapterGenerating, setChapterGenerating] = useState(false);
  const [outlinePlan, setOutlinePlan] = useState<OutlinePlan | null>(null);
  const actionBusy = action.status?.phase === "loading";
  const runBtn = async (
    key: string,
    loadingMessage: string,
    fn: () => Promise<string | void>,
    successMessage?: string
  ) => {
    setActiveBtn(key);
    try {
      return await action.run(loadingMessage, fn, successMessage);
    } finally {
      setActiveBtn(null);
    }
  };

  const load = async () => {
    const [b, chs, fs, plan] = await Promise.all([
      api.get<Book>(`/books/${id}`),
      api.get<Chapter[]>(`/books/${id}/chapters`),
      api.get<Foreshadowing[]>(`/books/${id}/foreshadowing`),
      api.get<OutlinePlan | null>(`/books/${id}/outline/plan`).catch(() => null),
    ]);
    setOutlinePlan(plan);
    setBook(b);
    setChapters(chs);
    setForeshadowings(fs);
    const target = b.metadata?.target_chapter_count;
    if (typeof target === "number" && target >= 5 && target <= 300) {
      setOutlineChapterCount(target);
    }
    if (!activeChapter && chs.length) setActiveChapter(chs[0]);
  };

  useEffect(() => {
    if (user) {
      load();
    }
  }, [id, user]);

  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t && TAB_KEYS.includes(t as Tab)) {
      setTab(t as Tab);
    } else {
      setTab("write");
    }
  }, [id]);

  const setTabAndUrl = (t: Tab) => {
    setTab(t);
    router.replace(`/books/${id}?tab=${t}`, { scroll: false });
  };

  const generateWorld = () =>
    runBtn(
      "world",
      "正在学习参考作品并建立逻辑观，随后生成世界观…",
      async () => {
        await api.post(`/books/${id}/world/generate`);
        await load();
      },
      "世界观已生成，可在「世界观」页查看"
    );

  const addChapterAtEnd = async () => {
    await runBtn(
      "add-chapter",
      "正在添加章节…",
      async () => {
        const sorted = [...chapters].sort((a, b) => a.order_index - b.order_index);
        const insertAfter = sorted.length ? sorted[sorted.length - 1].order_index : null;
        const out = await api.post<{ chapter_id: string; order_index: number; title: string }>(
          `/books/${id}/outline/chapters`,
          {
            title: `第${sorted.length + 1}章`,
            insert_after: insertAfter,
          }
        );
        const chs = await api.get<Chapter[]>(`/books/${id}/chapters`);
        setChapters(chs);
        const created = chs.find((c) => c.id === out.chapter_id);
        if (created) setActiveChapter(created);
        return `已添加「${out.title}」`;
      }
    );
  };

  const resetOutline = async () => {
    if (!confirm("将删除全书分卷与章节（含已写正文），并恢复为空白第一章。确定继续？")) return;
    await runBtn(
      "outline-reset",
      "正在重置大纲结构…",
      async () => {
        await api.post(`/books/${id}/outline/reset`);
        await load();
      },
      "大纲已重置为空白第一章"
    );
  };

  const deleteBook = async () => {
    if (!book || !confirm(`确定删除《${book.title}》？不可恢复。`)) return;
    const ok = await runBtn(
      "delete",
      "正在删除书籍…",
      async () => {
        await api.delete(`/books/${id}`);
      },
      "书籍已删除"
    );
    if (ok) router.push("/dashboard");
  };

  const bootstrapStyle = async () => {
    const sample = prompt("粘贴一段你喜欢的网文片段：");
    if (!sample) return;
    await runBtn(
      "style",
      "正在从片段提取个人文风…",
      async () => {
        await api.post(`/books/${id}/style/bootstrap`, { fragments: [sample] });
      },
      "风格卡已提取并保存"
    );
  };

  const generatedCount = chapters.filter((c) => (c.content || "").trim()).length;

  const exportBook = (format: "txt" | "md" | "docx") =>
    runBtn(
      `export-${format}`,
      `正在导出正文 ${format.toUpperCase()}…`,
      async () => {
        await api.download(
          `/books/${id}/export?format=${format}&only_generated=true`,
          `${book?.title || "book"}.${format}`
        );
        return `已下载 ${generatedCount} 章正文（${format.toUpperCase()}）`;
      }
    );

  const exportOutline = (format: "txt" | "md" | "docx") =>
    runBtn(
      `export-outline-${format}`,
      `正在导出目录大纲 ${format.toUpperCase()}…`,
      async () => {
        await api.download(
          `/books/${id}/export-outline?format=${format}`,
          `${book?.title || "book"}_目录大纲.${format}`
        );
        return `已下载全书目录大纲（${chapters.length} 章，${format.toUpperCase()}）`;
      }
    );

  const syncCharacters = async () => {
    if (!confirm("将根据梗概与已写正文同步人物表，统一主角名与人物关系。确定继续？")) {
      return;
    }
    const replace = confirm("是否清空现有人物后重建？\n确定 = 清空并重建（名称混乱时推荐）\n取消 = 仅补充缺失人物");
    await runBtn(
      "sync",
      "正在同步人物表（调用 AI），请稍候…",
      async () => {
        const chars = await api.post<{ name: string }[]>(
          `/books/${id}/characters/bootstrap?replace=${replace}`
        );
        return `人物表已更新，共 ${chars.length} 人。请确认主角姓名后再写作。`;
      }
    );
  };

  if (!book) {
    return (
      <RequireAuth>
        <p style={{ padding: "2rem", color: "var(--muted)" }}>加载中…</p>
      </RequireAuth>
    );
  }

  return (
    <RequireAuth>
      <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <AppTopBar sticky backHref="/dashboard" backLabel="书架" title={book.title}>
        <nav className="workspace-tabs" aria-label="书籍工作台导航">
          {(["write", "outline", "world", "characters", "narrative", "foreshadowing", "ai", "settings"] as Tab[]).map((t) => (
            <button
              key={t}
              className={`workspace-tab${tab === t ? " is-active" : ""}`}
              onClick={() => setTabAndUrl(t)}
            >
              {
                {
                  ai: "AI 助手",
                  write: "写作",
                  outline: "大纲",
                  world: "世界观",
                  characters: "人物图谱",
                  narrative: "叙事状态",
                  foreshadowing: "伏笔",
                  settings: "设置",
                }[t]
              }
            </button>
          ))}
        </nav>
      </AppTopBar>

      <main
        className={tab === "write" || chapterGenerating ? "book-workspace-main book-workspace-main--write" : undefined}
        style={{ flex: 1, padding: tab === "write" || chapterGenerating ? undefined : "1rem 1.5rem" }}
      >
        <ActionStatusBar status={action.status} onDismiss={action.clear} />
        {chapterGenerating && tab !== "write" && activeChapter && (
          <div
            className="action-status action-status--loading"
            style={{ marginBottom: "1rem" }}
            role="status"
          >
            <span className="spinner" aria-hidden />
            <span style={{ flex: 1 }}>
              正在生成「{activeChapter.title || `第${activeChapter.order_index}章`}」正文，可切换页面查看，生成不会中断
            </span>
            <button type="button" className="btn btn-primary" style={{ fontSize: "0.8rem" }} onClick={() => setTabAndUrl("write")}>
              回到写作
            </button>
          </div>
        )}
        {tab === "ai" && (
          <AiHub
            bookId={id}
            onNavigateWrite={() => setTabAndUrl("write")}
            onNavigateOutline={() => setTabAndUrl("outline")}
            onAfterAction={load}
          />
        )}

        {tab === "write" && !chapterGenerating && !activeChapter && (
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            <p style={{ color: "var(--muted)", margin: 0 }}>
              暂无章节。可点击下方添加第一章，或到「大纲」批量设定章节数。
            </p>
            <ChapterNavigator
              chapters={[]}
              onSelect={() => {}}
              onAddChapter={addChapterAtEnd}
              addChapterBusy={activeBtn === "add-chapter"}
              addChapterDisabled={actionBusy}
            />
          </div>
        )}

        {(tab === "write" || chapterGenerating) && activeChapter && (
          <div
            className="write-page-shell"
            style={{ display: tab === "write" ? "block" : "none" }}
            aria-hidden={tab !== "write"}
          >
            <ChapterNavigator
              chapters={chapters}
              activeId={activeChapter.id}
              lockOtherChapters={chapterGenerating}
              onSelect={(ch) => setActiveChapter(ch)}
              onAddChapter={addChapterAtEnd}
              addChapterBusy={activeBtn === "add-chapter"}
              addChapterDisabled={actionBusy || chapterGenerating}
            />
            <ChapterEditor
              key={activeChapter.id}
              chapter={activeChapter}
              chapters={chapters}
              foreshadowings={foreshadowings}
              onGeneratingChange={setChapterGenerating}
              onUpdate={(ch) => {
                setActiveChapter(ch);
                setChapters((prev) => prev.map((c) => (c.id === ch.id ? ch : c)));
              }}
              onRelatedDataChanged={() => {
                void api
                  .get<Foreshadowing[]>(`/books/${id}/foreshadowing`)
                  .then(setForeshadowings)
                  .catch(() => {});
              }}
            />
          </div>
        )}

        {tab === "outline" && (
          <div>
            <NarrativeLogicPanel bookId={id} onStudied={() => void load()} />
            <section className="card" style={{ marginBottom: "1rem" }}>
              <h3 className="panel-title">大纲与章节</h3>
              <p className="panel-subtitle">
                流程：配置诊断规则 → 学习叙事逻辑 → 选择「全书一次性」或「分阶段」生成大纲 → 到「写作」页逐章生成正文。
              </p>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "0.75rem",
                flexWrap: "wrap",
                marginBottom: "1rem",
              }}
            >
              <label className="inline-field">
                目标章节数
                <input
                  type="number"
                  min={5}
                  max={300}
                  step={1}
                  value={outlineChapterCount}
                  onChange={(e) => setOutlineChapterCount(Number(e.target.value))}
                  style={{ width: 88 }}
                  disabled={actionBusy}
                />
              </label>
            </div>
              <label className="field-label">
                创作指引（可选）
              </label>
              <textarea
                rows={4}
                style={{ width: "100%", resize: "vertical", minHeight: 88, marginBottom: "0.75rem" }}
                placeholder="例：前段偏宅斗，中段加大权谋；或：加强第 10–15 章反派压迫感"
                value={outlineFeedback}
                onChange={(e) => setOutlineFeedback(e.target.value)}
                disabled={actionBusy}
              />
              <OutlinePlanPanel
                bookId={id}
                plan={outlinePlan}
                onPlanChange={setOutlinePlan}
                chapterCount={outlineChapterCount}
                userFeedback={outlineFeedback}
                chapterSlotCount={chapters.length}
                writtenChapterCount={chapters.filter((c) => (c.content || "").trim()).length}
                disabled={actionBusy}
                activeBtn={activeBtn}
                runBtn={runBtn}
                onAfterAction={load}
              />
            </section>

            <BookRuleAnalyticsPanel
              bookId={id}
              onOpenChapter={(orderIndex) => {
                const target = chapters.find((ch) => ch.order_index === orderIndex);
                if (target) {
                  setActiveChapter(target);
                  setTabAndUrl("write");
                }
              }}
            />

            <OutlineCatalogEditor
              bookId={id}
              chapters={chapters}
              onRefresh={load}
              disabled={actionBusy}
              onOpenChapter={(ch) => {
                setActiveChapter(ch);
                setTabAndUrl("write");
              }}
            />
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center", marginTop: "1rem" }}>
              <BookExportPanel
                generatedCount={generatedCount}
                chapterCount={chapters.length}
                activeBtn={activeBtn}
                actionBusy={actionBusy}
                onExport={exportBook}
                onExportOutline={exportOutline}
              />
              <BusyButton
                className="btn btn-ghost"
                style={{ color: "var(--danger)", marginLeft: "auto" }}
                busy={activeBtn === "outline-reset"}
                busyLabel="重置中…"
                disabled={actionBusy}
                onClick={resetOutline}
              >
                重置为空白第一章
              </BusyButton>
            </div>
          </div>
        )}

        {tab === "world" && (
          <div>
            <p style={{ fontSize: "0.85rem", color: "var(--muted)", marginBottom: "0.75rem" }}>
              世界观提供人物、势力与规则基础；诊断规则包会在章节生成与诊断时结合世界观、章节卡和记忆上下文约束正文。
            </p>
            <div className="card">
            <BusyButton
              className="btn btn-primary"
              busy={activeBtn === "world"}
              busyLabel="生成中…"
              disabled={actionBusy}
              onClick={generateWorld}
            >
              AI 生成世界观
            </BusyButton>
            <WorldPanel bookId={id} />
            </div>
          </div>
        )}

        {tab === "characters" && (
          <CharacterGraphPanel
            bookId={id}
            chapters={chapters}
            activeChapter={activeChapter}
            disabled={actionBusy}
            activeBtn={activeBtn}
            runBtn={runBtn}
          />
        )}

        {tab === "narrative" && (
          <NarrativeStatePanel
            bookId={id}
            activeChapter={activeChapter}
            disabled={actionBusy}
            activeBtn={activeBtn}
            runBtn={runBtn}
          />
        )}

        {tab === "foreshadowing" && (
          <div className="card">
            <h3>伏笔追踪</h3>
            <ul style={{ listStyle: "none", marginTop: "1rem" }}>
              {foreshadowings.map((f) => (
                <li key={f.id} style={{ padding: "0.5rem 0", borderBottom: "1px solid var(--border)" }}>
                  <span style={{ color: f.status === "open" ? "var(--warn)" : "var(--success)" }}>
                    [{f.status}]
                  </span>{" "}
                  {f.description}
                  <span style={{ color: "var(--muted)", fontSize: "0.8rem", marginLeft: "0.5rem" }}>
                    {f.importance}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {tab === "settings" && (
          <div style={{ display: "grid", gap: "1rem", maxWidth: 760 }}>
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            <p style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
              若出现主角名混乱、关系错乱、场景重复，请先「同步人物表」，再对已有章节执行「保存并校验」或「一键修订」。
            </p>
            <BusyButton
              className="btn btn-primary"
              busy={activeBtn === "sync"}
              busyLabel="同步中…"
              disabled={actionBusy}
              onClick={syncCharacters}
            >
              同步人物表（锁定主角名与关系）
            </BusyButton>
            <BusyButton className="btn btn-ghost" busy={activeBtn === "style"} busyLabel="处理中…" disabled={actionBusy} onClick={bootstrapStyle}>
              提取个人文风
            </BusyButton>
            <p style={{ fontSize: "0.8rem", color: "var(--muted)", margin: 0 }}>
              导出正文与目录请前往「大纲」页。
            </p>
            {hasPermission("training:manage") ? (
              <Link href="/admin/training" className="btn btn-ghost">训练师后台</Link>
            ) : null}
            <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "0.5rem 0" }} />
            <BusyButton
              className="btn btn-ghost"
              style={{ color: "var(--danger)" }}
              busy={activeBtn === "delete"}
              busyLabel="删除中…"
              disabled={actionBusy}
              onClick={deleteBook}
            >
              从书架删除本书
            </BusyButton>
          </div>
          <NovelRuleConfigPanel bookId={id} onSaved={load} />
          </div>
        )}
      </main>
      </div>
    </RequireAuth>
  );
}

function WorldPanel({ bookId }: { bookId: string }) {
  const [world, setWorld] = useState<Record<string, unknown> | null>(null);
  useEffect(() => {
    api.get<Record<string, unknown> | null>(`/books/${bookId}/world`).then(setWorld);
  }, [bookId]);
  if (!world) return <p style={{ marginTop: "1rem", color: "var(--muted)" }}>尚未设定世界观</p>;
  return (
    <pre style={{ marginTop: "1rem", fontSize: "0.85rem", whiteSpace: "pre-wrap" }}>
      {JSON.stringify(world, null, 2)}
    </pre>
  );
}

function BookRuleAnalyticsPanel({
  bookId,
  onOpenChapter,
}: {
  bookId: string;
  onOpenChapter: (orderIndex: number) => void;
}) {
  const [analytics, setAnalytics] = useState<BookRuleAnalyticsOut | null>(null);
  const [busy, setBusy] = useState(false);

  const loadAnalytics = async () => {
    setBusy(true);
    try {
      const data = await api.get<BookRuleAnalyticsOut>(`/books/${bookId}/rule-analytics`);
      setAnalytics(data);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void loadAnalytics();
  }, [bookId]);

  if (!analytics) {
    return (
      <section className="card" style={{ marginBottom: "1rem" }}>
        <p style={{ color: "var(--muted)", margin: 0 }}>正在加载章节诊断分析…</p>
      </section>
    );
  }

  const topIssues = Object.entries(analytics.issue_counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6);
  const attention = analytics.chapters.filter((ch) => ch.has_content && (!ch.checked || !ch.pace_passed));

  return (
    <section className="card" style={{ marginBottom: "1rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: "0.75rem", alignItems: "center" }}>
        <div>
          <h3 className="panel-title">全书诊断分析</h3>
          <p className="panel-subtitle" style={{ marginBottom: 0 }}>
            已写 {analytics.generated_count} 章 · 已检查 {analytics.checked_count} 章 · 通过率 {Math.round(analytics.pass_rate * 100)}%
          </p>
        </div>
        <BusyButton className="btn btn-ghost" busy={busy} busyLabel="刷新中…" onClick={loadAnalytics}>
          刷新
        </BusyButton>
      </div>
      <div className="metric-grid" style={{ marginTop: "0.75rem" }}>
        <MetricCard label="通过章节" value={`${analytics.passed_count}/${analytics.checked_count || 0}`} />
        <MetricCard label="严重问题" value={analytics.severity_counts.block || 0} />
        <MetricCard label="建议问题" value={analytics.severity_counts.warn || 0} />
        <MetricCard label="未检查" value={analytics.unchecked_chapters.length} />
      </div>
      {topIssues.length > 0 && (
        <p style={{ marginTop: "0.75rem", fontSize: "0.82rem", color: "var(--muted)" }}>
          高频问题：{topIssues.map(([k, v]) => `${PACE_CATEGORY_LABEL[k] || k} ${v}`).join("；")}
        </p>
      )}
      {analytics.version_mismatch_chapters.length > 0 && (
        <p style={{ marginTop: "0.5rem", fontSize: "0.8rem", color: "var(--warn)" }}>
          {analytics.version_mismatch_chapters.length} 章使用旧规则版本检查，建议重新执行「校验节奏」。
        </p>
      )}
      {attention.length > 0 && (
        <div style={{ marginTop: "0.75rem", display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          {attention.slice(0, 12).map((ch) => (
            <button
              key={ch.chapter_id}
              type="button"
              className="btn btn-ghost"
              style={{ fontSize: "0.75rem" }}
              onClick={() => onOpenChapter(ch.order_index)}
            >
              第{ch.order_index}章 {ch.checked ? `${ch.blocking_count}严重` : "未检查"}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

function MetricCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="metric-card">
      <div className="metric-card-label">{label}</div>
      <div className="metric-card-value">{value}</div>
    </div>
  );
}

function NovelRuleConfigPanel({ bookId, onSaved }: { bookId: string; onSaved: () => void }) {
  const [config, setConfig] = useState<NovelConfig | null>(null);
  const [packLabel, setPackLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    api.get<NovelConfig>(`/books/${bookId}/novel-config`).then(setConfig);
    api
      .get<{ pack_label: string }>(`/books/${bookId}/diagnosis/rule-pack`)
      .then((p) => setPackLabel(p.pack_label))
      .catch(() => setPackLabel(""));
  }, [bookId]);

  const update = <K extends keyof NovelConfig>(key: K, value: NovelConfig[K]) => {
    setConfig((prev) => (prev ? { ...prev, [key]: value } : prev));
  };

  const updateList = (key: keyof NovelConfig, value: string) => {
    const list = value
      .split(/[\n,，]/)
      .map((item) => item.trim())
      .filter(Boolean);
    setConfig((prev) => (prev ? ({ ...prev, [key]: list } as NovelConfig) : prev));
  };

  const autoBuild = async () => {
    setBusy(true);
    setMessage("");
    try {
      const next = await api.post<NovelConfig>(`/books/${bookId}/novel-config/auto-build`);
      setConfig(next);
      setMessage("已根据题材自动生成规则配置");
      onSaved();
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!config) return;
    setBusy(true);
    setMessage("");
    try {
      const next = await api.put<NovelConfig>(`/books/${bookId}/novel-config`, config);
      setConfig(next);
      setMessage("规则配置已保存");
      onSaved();
    } finally {
      setBusy(false);
    }
  };

  if (!config) {
    return <div className="card"><p style={{ color: "var(--muted)" }}>正在加载诊断规则配置…</p></div>;
  }

  return (
    <div className="card" style={{ display: "grid", gap: "0.75rem" }}>
      <div>
        <h3 className="panel-title">诊断规则配置</h3>
        <p className="panel-subtitle" style={{ marginBottom: 0 }}>
          按题材规则包与平台参数驱动章节卡、AI 诊断与局部修复。当前题材包：
          {packLabel ? ` ${packLabel}` : " （加载中）"}
          。修改后建议对已写章节重新诊断。
        </p>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: "0.75rem" }}>
        <LabeledInput label="小说类型" value={config.novel_type} onChange={(v) => update("novel_type", v)} disabled={busy} />
        <LabeledInput label="平台" value={config.platform} onChange={(v) => update("platform", v)} disabled={busy} />
        <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
          节奏模式
          <select
            value={config.pace}
            disabled={busy}
            onChange={(e) => update("pace", e.target.value)}
            style={{ width: "100%", marginTop: "0.25rem" }}
          >
            <option value="fast">快速：高冲突、高钩子</option>
            <option value="medium">中速：允许铺垫但保持主线推进</option>
            <option value="slow">慢速：偏角色陪伴和氛围</option>
          </select>
        </label>
        <LabeledInput label="风格" value={config.style} onChange={(v) => update("style", v)} disabled={busy} />
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: "0.75rem" }}>
        <NumberInput label="情绪密度" value={config.emotion_density} onChange={(v) => update("emotion_density", v)} disabled={busy} />
        <NumberInput label="对话比例" value={config.dialogue_ratio} onChange={(v) => update("dialogue_ratio", v)} disabled={busy} />
        <NumberInput label="环境上限" value={config.environment_ratio} onChange={(v) => update("environment_ratio", v)} disabled={busy} />
        <NumberInput label="心理上限" value={config.inner_monologue_ratio} onChange={(v) => update("inner_monologue_ratio", v)} disabled={busy} />
        <NumberInput label="冲突密度" value={config.conflict_ratio} onChange={(v) => update("conflict_ratio", v)} disabled={busy} />
        <NumberInput label="钩子密度" value={config.hook_density} onChange={(v) => update("hook_density", v)} disabled={busy} />
        <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
          反转周期
          <input
            type="number"
            min={1}
            max={20}
            value={config.twist_frequency}
            disabled={busy}
            onChange={(e) => update("twist_frequency", Number(e.target.value))}
            style={{ width: "100%", marginTop: "0.25rem" }}
          />
        </label>
        <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
          目标章字数
          <input
            type="number"
            min={800}
            max={8000}
            value={config.chapter_words}
            disabled={busy}
            onChange={(e) => update("chapter_words", Number(e.target.value))}
            style={{ width: "100%", marginTop: "0.25rem" }}
          />
        </label>
      </div>
      <RuleListField label="剧情驱动" value={config.plot_drive} disabled={busy} onChange={(v) => updateList("plot_drive", v)} />
      <RuleListField label="爽点模型" value={config.shuangdian} disabled={busy} onChange={(v) => updateList("shuangdian", v)} />
      <RuleListField label="钩子类型" value={config.hook_types} disabled={busy} onChange={(v) => updateList("hook_types", v)} />
      <RuleListField label="禁止项" value={config.forbidden} disabled={busy} onChange={(v) => updateList("forbidden", v)} />
      <RuleListField label="节奏规则" value={config.rhythm_rules} disabled={busy} onChange={(v) => updateList("rhythm_rules", v)} />
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
        <BusyButton className="btn btn-primary" busy={busy} busyLabel="处理中…" disabled={busy} onClick={save}>
          保存规则配置
        </BusyButton>
        <BusyButton className="btn btn-ghost" busy={busy} busyLabel="生成中…" disabled={busy} onClick={autoBuild}>
          根据题材自动生成
        </BusyButton>
        {message && <span style={{ fontSize: "0.8rem", color: "var(--success)" }}>{message}</span>}
      </div>
    </div>
  );
}

function LabeledInput({
  label,
  value,
  disabled,
  onChange,
}: {
  label: string;
  value: string;
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
      {label}
      <input value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} style={{ width: "100%", marginTop: "0.25rem" }} />
    </label>
  );
}

function NumberInput({
  label,
  value,
  disabled,
  onChange,
}: {
  label: string;
  value: number;
  disabled?: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
      {label}
      <input
        type="number"
        min={0}
        max={1}
        step={0.05}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
        style={{ width: "100%", marginTop: "0.25rem" }}
      />
    </label>
  );
}

function RuleListField({
  label,
  value,
  disabled,
  onChange,
}: {
  label: string;
  value: string[];
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <label style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
      {label}
      <textarea
        rows={3}
        value={value.join("\n")}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        style={{ width: "100%", marginTop: "0.25rem", resize: "vertical" }}
      />
    </label>
  );
}
