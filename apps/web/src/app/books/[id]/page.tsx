"use client";

import Link from "next/link";
import { AppTopBar } from "@/components/AppTopBar";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Book, Chapter, Foreshadowing, PeerReviewReport } from "@webnovel/shared";
import { PeerReviewPanel } from "@/components/PeerReviewPanel";
import { api } from "@/lib/api";
import { ChapterEditor } from "@/components/ChapterEditor";
import { AiHub } from "@/components/AiHub";
import { NarrativeLogicPanel } from "@/components/NarrativeLogicPanel";
import { BookExportPanel } from "@/components/BookExportPanel";
import { ChapterNavigator } from "@/components/ChapterNavigator";
import { OutlineCatalogEditor } from "@/components/OutlineCatalogEditor";
import { OutlinePlanPanel, type OutlinePlan } from "@/components/OutlinePlanPanel";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";

type Tab = "ai" | "write" | "outline" | "world" | "foreshadowing" | "settings";

const TAB_KEYS: Tab[] = ["ai", "write", "outline", "world", "foreshadowing", "settings"];

/** 最后一章有正文（不含 AI 摘要）的下一章序号 */
function suggestReviseFromOrder(chapters: Chapter[]) {
  let lastWithBody = 0;
  for (const c of chapters) {
    if ((c.content || "").trim()) {
      lastWithBody = Math.max(lastWithBody, c.order_index);
    }
  }
  return lastWithBody > 0 ? lastWithBody + 1 : 1;
}

const ARC_LINE_RE =
  /(?:^|\n)\s*(?:第)?\d+\s*[~～\-—至到]\s*(?:第)?\d+\s*章?\s*[：:][^\n]*/g;

/** 去掉分阶段规划行，保留纯修改意见（若全是规划行则退回原文） */
function extractRevisionFeedback(text: string): string {
  const stripped = text.replace(ARC_LINE_RE, "").trim();
  return stripped || text.trim();
}

function countChaptersWithBody(chapters: Chapter[]) {
  return chapters.filter((c) => (c.content || "").trim()).length;
}

/** 从「1~30章：主题」等行推断末章序号，用于自动对齐目标章节数 */
function inferChapterCountFromArcs(text: string): number | null {
  const re = /^\s*(?:第)?(\d+)\s*[~～\-—至到]\s*(?:第)?(\d+)\s*章?\s*[：:]/gm;
  let maxEnd = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const end = parseInt(m[2], 10);
    if (end > maxEnd) maxEnd = end;
  }
  return maxEnd > 0 ? maxEnd : null;
}

export default function BookWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [book, setBook] = useState<Book | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [foreshadowings, setForeshadowings] = useState<Foreshadowing[]>([]);
  const [activeChapter, setActiveChapter] = useState<Chapter | null>(null);
  const [tab, setTab] = useState<Tab>("write");
  const [outlineChapterCount, setOutlineChapterCount] = useState(30);
  const [outlineFeedback, setOutlineFeedback] = useState("");
  const [outlineReviseFrom, setOutlineReviseFrom] = useState(1);
  const [outlineReviseAutoAfterWritten, setOutlineReviseAutoAfterWritten] = useState(true);
  const action = useActionFeedback();
  const [activeBtn, setActiveBtn] = useState<string | null>(null);
  const [chapterGenerating, setChapterGenerating] = useState(false);
  const [outlinePeerReview, setOutlinePeerReview] = useState<PeerReviewReport | null>(null);
  const [outlinePlan, setOutlinePlan] = useState<OutlinePlan | null>(null);
  const actionBusy = action.status?.phase === "loading";
  const hasArcLines = inferChapterCountFromArcs(outlineFeedback) != null;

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
    setOutlineReviseFrom(suggestReviseFromOrder(chs));
    setForeshadowings(fs);
    const target = b.metadata?.target_chapter_count;
    if (typeof target === "number" && target >= 5 && target <= 300) {
      setOutlineChapterCount(target);
    }
    if (!activeChapter && chs.length) setActiveChapter(chs[0]);
  };

  useEffect(() => {
    load();
  }, [id]);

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

  const generateOutline = async (regenerate = false) => {
    const feedback = outlineFeedback.trim();
    const inferred = inferChapterCountFromArcs(feedback);
    if (inferred != null && !regenerate) {
      action.setStatus({
        phase: "error",
        message: "已识别分阶段规划，请使用下方「解析生成计划」后逐阶段生成，避免一次性请求超时",
      });
      return;
    }
    if (inferred != null && regenerate) {
      if (
        !confirm(
          "检测到分阶段规划。一次性重新生成全书可能因耗时而失败，建议使用「分阶段生成计划」。仍要一次性重新生成？"
        )
      ) {
        return;
      }
    }
    let count = outlineChapterCount;
    if (inferred != null && (!Number.isFinite(count) || count < inferred)) {
      count = inferred;
    }
    if (!Number.isFinite(count) || count < 5 || count > 300) {
      action.setStatus({
        phase: "error",
        message: inferred
          ? `章节数须在 5–300 之间（分阶段规划末章为 ${inferred}，请将目标章节数设为 ${inferred}）`
          : "章节数须在 5–300 之间",
      });
      return;
    }
    const msg = regenerate
      ? feedback
        ? `将清空现有章节、正文与伏笔，并按您的意见重新生成约 ${count} 章大纲。确定继续？`
        : `将清空现有章节、正文与伏笔，并重新 AI 生成约 ${count} 章大纲（含新伏笔规划）。确定继续？`
      : `将替换现有大纲结构、清空伏笔，并 AI 生成约 ${count} 章。确定继续？`;
    if (!confirm(msg)) return;
    const body = {
      replace: true,
      chapter_count: count,
      user_feedback: feedback,
    };
    await runBtn(
      regenerate ? "outline-regen" : "outline-gen",
      regenerate
        ? `正在按您的分阶段规划重新生成 ${count} 章大纲（长篇约需数分钟，请勿关闭页面）…`
        : `正在 AI 生成 ${count} 章大纲（长篇约需数分钟，请勿关闭页面）…`,
      async () => {
        const res = regenerate
          ? await api.post<{ chapter_count: number; target_chapter_count?: number }>(
              `/books/${id}/outline/regenerate`,
              body
            )
          : await api.post<{ chapter_count: number; target_chapter_count?: number }>(
              `/books/${id}/outline/generate`,
              body
            );
        await load();
        const target = res.target_chapter_count;
        if (target && res.chapter_count === target) {
          return `大纲已生成，共 ${res.chapter_count} 章（与设定一致）`;
        }
        if (target) {
          return `大纲已生成 ${res.chapter_count} 章（目标 ${target} 章）`;
        }
        return `大纲已生成，共 ${res.chapter_count} 章`;
      }
    );
  };

  const reviseOutline = async (tailOnly: boolean) => {
    const rawFeedback = outlineFeedback.trim();
    const feedback = extractRevisionFeedback(rawFeedback);
    if (!feedback) {
      action.setStatus({ phase: "error", message: "请填写大纲修改意见" });
      return;
    }
    if (!chapters.length) {
      action.setStatus({ phase: "error", message: "请先生成全书大纲" });
      return;
    }
    const maxOrder = Math.max(...chapters.map((c) => c.order_index));
    const bodyCount = countChaptersWithBody(chapters);

    if (tailOnly) {
      const from = outlineReviseAutoAfterWritten
        ? suggestReviseFromOrder(chapters)
        : Math.floor(Number(outlineReviseFrom));

      if (!outlineReviseAutoAfterWritten) {
        if (!Number.isFinite(from) || from < 1 || from > maxOrder) {
          action.setStatus({
            phase: "error",
            message: `起始章须在 1–${maxOrder} 之间`,
          });
          return;
        }
      }

      if (from > maxOrder) {
        action.setStatus({
          phase: "error",
          message:
            "按正文判断，全书已无后续章节可修订。请取消「从已写正文之后续改」并手动指定起始章，或使用「修正全书大纲」。",
        });
        return;
      }

      if (bodyCount === 0) {
        action.setStatus({
          phase: "error",
          message:
            "尚无章节正文。请先在「写作」页写几章，或取消「从已写正文之后续改」后手动填写从第几章起重修大纲。",
        });
        return;
      }

      if (from <= 1) {
        action.setStatus({
          phase: "error",
          message:
            "无法确定后续起点（尚无已写正文之后的章节）。请取消自动定位并指定起始章，或使用「修正全书大纲」。",
        });
        return;
      }

      if (
        !confirm(
          `将锁定第 1–${from - 1} 章大纲与正文（共 ${from - 1} 章），仅 AI 修订第 ${from}–${maxOrder} 章大纲。确定继续？`
        )
      ) {
        return;
      }

      await runBtn(
        "outline-revise-tail",
        `正在保留前 ${from - 1} 章，修订第 ${from}–${maxOrder} 章大纲（请勿关闭页面）…`,
        async () => {
          const body = {
            user_feedback: feedback,
            refresh_foreshadowings: true,
            ...(outlineReviseAutoAfterWritten
              ? { auto_from_after_written: true }
              : { from_order_index: from }),
          };
          const res = await api.post<{ message: string }>(`/books/${id}/outline/revise`, body);
          await load();
          return res.message;
        }
      );
      return;
    }

    await runBtn(
      "outline-revise",
      "正在根据您的意见修订全书大纲（请勿关闭页面）…",
      async () => {
        const res = await api.post<{ message: string }>(`/books/${id}/outline/revise`, {
          user_feedback: feedback,
          refresh_foreshadowings: true,
        });
        await load();
        return res.message;
      }
    );
  };

  const runOutlinePeerReview = async () => {
    if (chapters.length === 0) {
      action.setStatus({ phase: "error", message: "请先生成大纲" });
      return;
    }
    await runBtn(
      "outline-peer-review",
      "正在调用各评审 AI 评审全书大纲…",
      async () => {
        const report = await api.post<PeerReviewReport>(`/books/${id}/outline/peer-review`);
        setOutlinePeerReview(report);
        return `大纲评审完成，综合 ${report.consensus_score.toFixed(1)}`;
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

  if (!book) return <p style={{ padding: "2rem", color: "var(--muted)" }}>加载中…</p>;

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <AppTopBar sticky backHref="/dashboard" backLabel="书架" title={book.title}>
        <nav style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
          {(["write", "outline", "world", "foreshadowing", "ai", "settings"] as Tab[]).map((t) => (
            <button
              key={t}
              className={`btn ${tab === t ? "btn-primary" : "btn-ghost"}`}
              onClick={() => setTabAndUrl(t)}
            >
              {
                {
                  ai: "AI 助手",
                  write: "写作",
                  outline: "大纲",
                  world: "世界观",
                  foreshadowing: "伏笔",
                  settings: "设置",
                }[t]
              }
            </button>
          ))}
        </nav>
      </AppTopBar>

      <main style={{ flex: 1, padding: "1rem 1.5rem" }}>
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
            onAfterAction={load}
          />
        )}

        {tab === "write" && !chapterGenerating && !activeChapter && (
          <div className="card">
            <p style={{ color: "var(--muted)" }}>暂无章节，请先到「大纲」生成或重置章节结构。</p>
          </div>
        )}

        {(tab === "write" || chapterGenerating) && activeChapter && (
          <div style={{ display: tab === "write" ? "block" : "none" }} aria-hidden={tab !== "write"}>
            <ChapterNavigator
              chapters={chapters}
              activeId={activeChapter.id}
              lockOtherChapters={chapterGenerating}
              onSelect={(ch) => setActiveChapter(ch)}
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
            <div className="card">
            <p style={{ marginBottom: "1rem", color: "var(--muted)" }}>
              从梗概 AI 展开分卷分章大纲（将先建立叙事逻辑观）。填写分阶段规划后请「解析生成计划」逐阶段生成；下方目录可手动改标题、情节点、顺序，或增删章节。若已写过正文，请先在「设置」同步人物表。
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
              <label style={{ fontSize: "0.9rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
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
              <span style={{ fontSize: "0.8rem", color: "var(--muted)" }}>长篇可设 300；填写分阶段规划时末章序号将自动对齐</span>
            </div>
            <div
              style={{
                marginBottom: "1rem",
                padding: "0.75rem",
                borderRadius: 8,
                border: "1px solid var(--border)",
                background: "rgba(0,0,0,0.12)",
              }}
            >
              <div style={{ fontSize: "0.8rem", color: "var(--accent)", marginBottom: "0.5rem", fontWeight: 600 }}>
                分阶段规划 / 大纲修改意见
              </div>
              <textarea
                rows={6}
                style={{ width: "100%", resize: "vertical", minHeight: 120, marginBottom: "0.65rem" }}
                placeholder={`分阶段示例（与目标章节数 300 联用）：\n1~30章：侯府生存+隐忍反击\n30~80章：嫁妆线+内宅斗争+第一次翻盘\n80~150章：离府/和离+外部势力+萧衍线\n150~220章：朝局+权谋+旧敌清算\n220~300章：夺嫡高潮+终极复仇+情感线收束\n\n修订示例：加强第 10–15 章反派压迫感…`}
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
                disabled={actionBusy}
                activeBtn={activeBtn}
                runBtn={runBtn}
                onAfterAction={load}
                hasArcLines={hasArcLines}
              />
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: "0.5rem",
                  alignItems: "center",
                  marginBottom: "0.65rem",
                }}
              >
                <label
                  style={{
                    fontSize: "0.8rem",
                    display: "flex",
                    alignItems: "center",
                    gap: "0.35rem",
                    cursor: "pointer",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={outlineReviseAutoAfterWritten}
                    onChange={(e) => setOutlineReviseAutoAfterWritten(e.target.checked)}
                    disabled={actionBusy}
                  />
                  从已写正文之后续改
                </label>
                {!outlineReviseAutoAfterWritten ? (
                  <label style={{ fontSize: "0.8rem", display: "flex", alignItems: "center", gap: "0.35rem" }}>
                    从第
                    <input
                      type="number"
                      min={1}
                      max={Math.max(1, chapters.length)}
                      value={outlineReviseFrom}
                      onChange={(e) => setOutlineReviseFrom(Number(e.target.value))}
                      style={{ width: 56 }}
                      disabled={actionBusy}
                    />
                    章起
                  </label>
                ) : (
                  <span style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                    建议从第 {suggestReviseFromOrder(chapters)} 章起（按已写正文，不含摘要）
                  </span>
                )}
              </div>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <BusyButton
                  className="btn btn-primary"
                  busy={activeBtn === "outline-revise-tail"}
                  busyLabel="修订中…"
                  disabled={actionBusy || chapters.length === 0}
                  onClick={() => void reviseOutline(true)}
                >
                  保留前文，修正后续大纲
                </BusyButton>
                <BusyButton
                  className="btn btn-ghost"
                  busy={activeBtn === "outline-revise"}
                  busyLabel="修订中…"
                  disabled={actionBusy || chapters.length === 0}
                  onClick={() => void reviseOutline(false)}
                >
                  修正全书大纲
                </BusyButton>
              </div>
              <p style={{ fontSize: "0.7rem", color: "var(--muted)", marginTop: "0.35rem" }}>
                创作至一半发现后续不合理时，用「保留前文」；前序章节大纲与正文不会被改写。「重新生成大纲」会清空全书。
              </p>
            </div>
            <div className="card" style={{ marginBottom: "1rem", padding: "0.75rem" }}>
              <h3 style={{ fontSize: "0.9rem", marginBottom: "0.5rem", color: "var(--accent)" }}>多 AI 大纲评审</h3>
              <PeerReviewPanel
                report={outlinePeerReview}
                busy={activeBtn === "outline-peer-review"}
                disabled={actionBusy || chapters.length === 0}
                onRun={() => void runOutlinePeerReview()}
                runLabel="评审全书大纲"
              />
            </div>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "1.5rem" }}>
              <BusyButton
                className="btn btn-primary"
                busy={activeBtn === "outline-gen"}
                busyLabel="生成中…"
                disabled={actionBusy}
                onClick={() => generateOutline(false)}
              >
                AI 生成大纲
              </BusyButton>
              <BusyButton
                className="btn btn-ghost"
                busy={activeBtn === "outline-regen"}
                busyLabel="生成中…"
                disabled={actionBusy}
                onClick={() => generateOutline(true)}
              >
                按上方规划重新生成
              </BusyButton>
              <BusyButton
                className="btn btn-ghost"
                busy={activeBtn === "outline-reset"}
                busyLabel="重置中…"
                disabled={actionBusy}
                onClick={resetOutline}
              >
                重置大纲
              </BusyButton>
            </div>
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
            <BookExportPanel
              generatedCount={generatedCount}
              chapterCount={chapters.length}
              activeBtn={activeBtn}
              actionBusy={actionBusy}
              onExport={exportBook}
              onExportOutline={exportOutline}
            />
            </div>
          </div>
        )}

        {tab === "world" && (
          <div>
            <NarrativeLogicPanel bookId={id} onStudied={() => void load()} />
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
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: "0.75rem", maxWidth: 480 }}>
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
            <BookExportPanel
              generatedCount={generatedCount}
              chapterCount={chapters.length}
              activeBtn={activeBtn}
              actionBusy={actionBusy}
              onExport={exportBook}
              onExportOutline={exportOutline}
              showHeading={false}
            />
            <Link href="/admin/training" className="btn btn-ghost">训练师后台</Link>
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
        )}
      </main>
    </div>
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
