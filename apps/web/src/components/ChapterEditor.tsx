"use client";

import { useEditor, EditorContent } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Placeholder from "@tiptap/extension-placeholder";
import { useCallback, useEffect, useRef, useState } from "react";
import type {
  Chapter,
  ChapterGenerateResult,
  ConsistencyIssue,
  ConsistencyReportOut,
  Foreshadowing,
  PaceIssue,
  PaceReportOut,
  PeerReviewReport,
  QualityReport,
} from "@webnovel/shared";
import { PeerReviewPanel } from "@/components/PeerReviewPanel";
import { api, streamChapterGenerate, streamChapterRegenerate } from "@/lib/api";
import { extractPartialChapterContent, plainTextToEditorHtml } from "@/lib/streamContent";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import { ChapterPriorRecap } from "@/components/ChapterPriorRecap";
import { ChapterExportButtons, type ExportFormat } from "@/components/ChapterExportButtons";
import DiffMatchPatch from "diff-match-patch";

const CATEGORY_LABEL: Record<string, string> = {
  name_confusion: "姓名混乱",
  relation_confusion: "关系混乱",
  scene_repeat: "场景重复",
  timeline: "时间线",
  logic: "逻辑",
  world: "世界观",
  character: "人物",
  relation: "关系",
  name: "姓名",
};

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
  missing_stage_climax: "缺少高潮",
  missing_cycle_shuangdian: "周期爽点不足",
};

type ChapterClearResult = {
  chapter: Chapter;
  stats: Record<string, number>;
};

type GenerateResult = Partial<ChapterGenerateResult>;

type Props = {
  chapter: Chapter;
  chapters: Chapter[];
  foreshadowings: Foreshadowing[];
  onUpdate: (ch: Chapter) => void;
  onGeneratingChange?: (generating: boolean) => void;
  /** 清空正文后刷新伏笔、人物状态等侧栏数据 */
  onRelatedDataChanged?: () => void;
};

function issuesFromChapter(ch: Chapter): ConsistencyIssue[] {
  const raw = ch.generation_meta?.consistency_issues;
  return Array.isArray(raw) ? (raw as ConsistencyIssue[]) : [];
}

export function ChapterEditor({
  chapter,
  chapters,
  foreshadowings,
  onUpdate,
  onGeneratingChange,
  onRelatedDataChanged,
}: Props) {
  const [guidance, setGuidance] = useState("");
  const [slowBrake, setSlowBrake] = useState(false);
  const [titleGenBusy, setTitleGenBusy] = useState(false);
  const [regenerateFeedback, setRegenerateFeedback] = useState("");
  const [generating, setGenerating] = useState(false);
  const [generatingAction, setGeneratingAction] = useState<"create" | "regenerate">("create");
  const [streamCharCount, setStreamCharCount] = useState(0);
  const streamRawRef = useRef("");
  const abortStreamRef = useRef<(() => void) | null>(null);
  const isStreamingRef = useRef(false);
  const flushScheduledRef = useRef(false);
  const userAbortedRef = useRef(false);
  const syncAbortRef = useRef<AbortController | null>(null);
  const [quality, setQuality] = useState<QualityReport | null>(null);
  const [polishDiff, setPolishDiff] = useState<{ original: string; polished: string } | null>(null);
  const [consistencyIssues, setConsistencyIssues] = useState<ConsistencyIssue[]>(() =>
    issuesFromChapter(chapter)
  );
  const [polishBusyLevel, setPolishBusyLevel] = useState<string | null>(null);
  const [consistencyAction, setConsistencyAction] = useState<"save" | "check" | "fix" | null>(null);
  const [paceAction, setPaceAction] = useState<"check" | "fix" | null>(null);
  const [qualityBusy, setQualityBusy] = useState(false);
  const [outlineSyncBusy, setOutlineSyncBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState<ExportFormat | null>(null);
  const [clearBusy, setClearBusy] = useState(false);
  const [peerReview, setPeerReview] = useState<PeerReviewReport | null>(null);
  const [peerReviewBusy, setPeerReviewBusy] = useState(false);
  const feedback = useActionFeedback();
  const chapterRef = useRef(chapter);
  const onUpdateRef = useRef(onUpdate);
  const generationChapterIdRef = useRef(chapter.id);
  chapterRef.current = chapter;
  onUpdateRef.current = onUpdate;

  const editor = useEditor(
    {
      extensions: [
        StarterKit,
        Placeholder.configure({ placeholder: "开始写作，或使用 AI 生成章节…" }),
      ],
      content: chapter.content
        ? `<p>${chapter.content.replace(/\n\n/g, "</p><p>").replace(/\n/g, "<br>")}</p>`
        : "",
      onUpdate: ({ editor: ed }) => {
        if (isStreamingRef.current) return;
        const ch = chapterRef.current;
        const text = ed.getText();
        if (text !== ch.content) {
          onUpdateRef.current({ ...ch, content: text });
        }
      },
    },
    [chapter.id]
  );

  useEffect(() => {
    if (!editor || isStreamingRef.current) return;
    if (chapter.content !== editor.getText()) {
      editor.commands.setContent(
        chapter.content ? `<p>${chapter.content.replace(/\n\n/g, "</p><p>").replace(/\n/g, "<br>")}</p>` : ""
      );
    }
    setConsistencyIssues(issuesFromChapter(chapter));
  }, [chapter.id, chapter.content, chapter.generation_meta, editor]);

  const applyChapter = useCallback(
    (ch: Chapter, contentOverride?: string) => {
      const content = contentOverride ?? ch.content;
      onUpdate({ ...ch, content });
      setConsistencyIssues(issuesFromChapter(ch));
      if (editor && content) {
        editor.commands.setContent(`<p>${content.replace(/\n\n/g, "</p><p>").replace(/\n/g, "<br>")}</p>`);
      }
    },
    [editor, onUpdate]
  );

  const consistencyResultMessage = (issues: ConsistencyIssue[], autoFixed?: boolean) => {
    if (autoFixed) {
      return "已根据前文设定自动修订连贯性问题，请过目正文。";
    }
    if (issues.length === 0) return "未发现连贯性问题";
    const blocking = issues.filter((i) => i.severity === "block").length;
    return blocking > 0
      ? `发现 ${issues.length} 处连贯性问题（${blocking} 处严重），可点击「一键修订」。`
      : `发现 ${issues.length} 处连贯性建议，可点击「一键修订」或手动修改。`;
  };

  const reloadChapter = async (chapterId = chapterRef.current.id) =>
    api.get<Chapter>(`/chapters/${chapterId}`);

  const runConsistencyCheck = async () => {
    const text = editor?.getText() || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写或生成章节正文" });
      return;
    }
    setConsistencyAction("check");
    await feedback.run(
      "正在对照前文与人物设定校验连贯性…",
      async () => {
        const report = await api.post<ConsistencyReportOut>(`/chapters/${chapter.id}/consistency-check`);
        const updated = await reloadChapter();
        applyChapter(updated);
        setConsistencyIssues(report.issues);
        return consistencyResultMessage(report.issues);
      }
    );
    setConsistencyAction(null);
  };

  const runConsistencyFix = async () => {
    const text = editor?.getText() || "";
    if (!text.trim()) return;
    setConsistencyAction("fix");
    await feedback.run(
      "正在根据问题说明自动修订正文…",
      async () => {
        const report = await api.post<ConsistencyReportOut>(`/chapters/${chapter.id}/consistency-fix`);
        const updated = await reloadChapter();
        if (report.content) {
          applyChapter(updated, report.content);
        } else {
          applyChapter(updated);
        }
        setConsistencyIssues(report.issues);
        if (report.auto_fixed) {
          return report.issues.length
            ? "已修订并再次校验，仍有问题请手动调整。"
            : "修订完成，连贯性已通过。";
        }
        throw new Error("未能自动修订，请根据右侧问题说明手动修改。");
      }
    );
    setConsistencyAction(null);
  };

  const runPaceCheck = async () => {
    const text = editor?.getText() || chapter.content || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写或生成章节正文" });
      return;
    }
    setPaceAction("check");
    await feedback.run(
      "正在按规则引擎校验节奏…",
      async () => {
        const report = await api.post<PaceReportOut>(`/chapters/${chapter.id}/pace-check`);
        const updated = await reloadChapter(chapter.id);
        applyChapter(updated);
        return report.passed
          ? `节奏检查通过，规则分 ${report.metrics.rule_score.toFixed(1)}`
          : `发现 ${report.issues.length} 个节奏问题，可一键修节奏`;
      }
    );
    setPaceAction(null);
  };

  const runPaceFix = async () => {
    const text = editor?.getText() || chapter.content || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写或生成章节正文" });
      return;
    }
    setPaceAction("fix");
    await feedback.run(
      "正在根据规则引擎自动修订节奏…",
      async () => {
        const report = await api.post<PaceReportOut>(`/chapters/${chapter.id}/pace-fix`);
        const updated = await reloadChapter(chapter.id);
        applyChapter(updated, report.content || updated.content);
        return report.passed
          ? "节奏修订完成，检查已通过"
          : `已修订，但仍有 ${report.issues.length} 个节奏问题需要手动处理`;
      }
    );
    setPaceAction(null);
  };

  const fillPaceRegenerateFeedback = () => {
    const suggestions = paceIssues
      .map((issue) => issue.suggestion || issue.message)
      .filter(Boolean)
      .join("；");
    if (!suggestions) return;
    setRegenerateFeedback(`按规则引擎修正本章节奏：${suggestions}`);
    feedback.setStatus({ phase: "success", message: "已把节奏建议填入重生成意见" });
  };

  const save = useCallback(async () => {
    const content = editor?.getText() || "";
    setConsistencyAction("save");
    await feedback.run(
      "正在保存并校验连贯性…",
      async () => {
        const ch = chapterRef.current;
        const updated = await api.patch<Chapter>(
          `/chapters/${ch.id}`,
          { title: ch.title, content },
          { check_consistency: true }
        );
        applyChapter(updated);
        const issues = issuesFromChapter(updated);
        return issues.length === 0
          ? "已保存，连贯性校验通过。"
          : consistencyResultMessage(issues);
      }
    );
    setConsistencyAction(null);
  }, [chapter, editor, applyChapter, feedback]);

  const flushStreamToEditor = useCallback(() => {
    flushScheduledRef.current = false;
    if (!editor || !isStreamingRef.current) return;
    const visible = extractPartialChapterContent(streamRawRef.current);
    editor.commands.setContent(plainTextToEditorHtml(visible), false);
    setStreamCharCount(visible.length);
    const dom = editor.view.dom;
    dom.scrollTop = dom.scrollHeight;
  }, [editor]);

  const scheduleStreamFlush = useCallback(() => {
    if (flushScheduledRef.current) return;
    flushScheduledRef.current = true;
    requestAnimationFrame(() => flushStreamToEditor());
  }, [flushStreamToEditor]);

  const abortStreamTransport = useCallback(() => {
    abortStreamRef.current?.();
    abortStreamRef.current = null;
    syncAbortRef.current?.abort();
    syncAbortRef.current = null;
  }, []);

  const releaseGenerationUi = useCallback(() => {
    isStreamingRef.current = false;
    editor?.setEditable(true);
    setGenerating(false);
    setStreamCharCount(0);
    streamRawRef.current = "";
  }, [editor]);

  /** @param cancelRequest 为 false 时仅收尾 UI，不中断已完成的流式请求 */
  const endStreaming = useCallback(
    (cancelRequest = true) => {
      if (cancelRequest) {
        abortStreamTransport();
      } else {
        abortStreamRef.current = null;
        syncAbortRef.current = null;
      }
      releaseGenerationUi();
    },
    [abortStreamTransport, releaseGenerationUi]
  );

  useEffect(() => {
    return () => {
      if (!isStreamingRef.current) return;
      userAbortedRef.current = true;
      abortStreamTransport();
      releaseGenerationUi();
    };
  }, [abortStreamTransport, releaseGenerationUi]);

  const finishGenerate = async (result: GenerateResult, targetChapterId: string) => {
    if (targetChapterId !== chapterRef.current.id) return;
    const updated = await reloadChapter(targetChapterId);
    const content = result.content || updated.content;
    applyChapter(
      {
        ...updated,
        title: result.title || updated.title,
        content,
      },
      content
    );
    const issues = result.consistency_issues?.length
      ? result.consistency_issues
      : issuesFromChapter(updated);
    setConsistencyIssues(issues);
    feedback.setStatus({
      phase: "success",
      message: consistencyResultMessage(issues, result.consistency_auto_fixed),
    });
  };

  const abortGenerate = useCallback(() => {
    userAbortedRef.current = true;
    const partial = extractPartialChapterContent(streamRawRef.current);
    const ch = chapterRef.current;
    endStreaming(true);
    if (partial.trim()) {
      onUpdateRef.current({ ...ch, content: partial });
      feedback.setStatus({
        phase: "success",
        message: `已中止生成，已保留 ${partial.length} 字草稿，可继续编辑或保存`,
      });
    } else {
      feedback.setStatus({ phase: "success", message: "已中止生成" });
    }
  }, [endStreaming, feedback]);

  const beginStreamingGeneration = (action: "create" | "regenerate", loadingMessage: string) => {
    generationChapterIdRef.current = chapterRef.current.id;
    userAbortedRef.current = false;
    streamRawRef.current = "";
    setStreamCharCount(0);
    setGeneratingAction(action);
    setGenerating(true);
    isStreamingRef.current = true;
    editor?.setEditable(false);
    editor?.commands.setContent("<p></p>", false);
    feedback.setStatus({ phase: "loading", message: loadingMessage });
  };

  const streamHandlers = (targetId: string, onFallback: (priorError?: string) => void) => ({
    onToken: (token: string) => {
      streamRawRef.current += token;
      scheduleStreamFlush();
    },
    onDone: async (data: unknown) => {
      if (userAbortedRef.current) return;
      try {
        await finishGenerate(data as GenerateResult, targetId);
      } finally {
        endStreaming(false);
      }
    },
    onError: (msg: string) => {
      if (userAbortedRef.current) return;
      endStreaming(false);
      void onFallback(msg);
    },
    onAbort: () => {
      if (!userAbortedRef.current) releaseGenerationUi();
    },
  });

  const chapterGenerateBody = () => ({
    mode: "slow_paced",
    temp_guidance: guidance,
    slow_brake: slowBrake,
    word_count_min: 1500,
    word_count_max: 2000,
  });

  const generate = () => {
    const targetId = chapterRef.current.id;
    const loading = slowBrake
      ? "AI 正在按减速模式写正文（完成后自动生成标题）…"
      : "AI 正在写正文（高节奏爽文，完成后自动生成标题）…";
    beginStreamingGeneration("create", loading);
    abortStreamRef.current = streamChapterGenerate(
      targetId,
      chapterGenerateBody(),
      streamHandlers(targetId, generateSync)
    );
  };

  const generateTitleFromContent = async () => {
    const text = editor?.getText() || chapter.content || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写或生成章节正文" });
      return;
    }
    setTitleGenBusy(true);
    await feedback.run(
      "正在根据正文生成章标题…",
      async () => {
        const res = await api.post<{ title: string }>(
          `/chapters/${chapter.id}/title/generate`
        );
        const updated = await reloadChapter(chapter.id);
        applyChapter({ ...updated, title: res.title }, updated.content);
        return `章标题已定为：${res.title}`;
      }
    );
    setTitleGenBusy(false);
  };

  const regenerate = (mode: "revise" | "regenerate") => {
    const text = editor?.getText() || chapterRef.current.content || "";
    const feedbackText = regenerateFeedback.trim();
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先有章节正文，再使用重新生成或修正" });
      return;
    }
    if (!feedbackText) {
      feedback.setStatus({ phase: "error", message: "请填写修改意见或疑问（AI 将据此调整正文）" });
      return;
    }
    const targetId = chapterRef.current.id;
    const loading =
      mode === "revise"
        ? "AI 正在根据您的意见修正本章，可随时中止…"
        : "AI 正在按大纲重写本章，可随时中止…";
    beginStreamingGeneration("regenerate", loading);
    abortStreamRef.current = streamChapterRegenerate(
      targetId,
      {
        user_feedback: feedbackText,
        mode,
        temp_guidance: guidance,
        word_count_min: 2500,
        word_count_max: 4000,
      },
      streamHandlers(targetId, (msg) => regenerateSync(mode, msg))
    );
  };

  const generateSync = async (priorError?: string) => {
    const targetId = chapterRef.current.id;
    generationChapterIdRef.current = targetId;
    userAbortedRef.current = false;
    streamRawRef.current = "";
    setGeneratingAction("create");
    setGenerating(true);
    isStreamingRef.current = true;
    editor?.setEditable(false);
    editor?.commands.setContent("<p></p>", false);
    feedback.setStatus({
      phase: "loading",
      message: slowBrake
        ? "AI 正在按减速模式写本章正文（完成后自动生成标题）…"
        : "AI 正在写本章正文（高节奏爽文，完成后自动生成标题）…",
    });

    const controller = new AbortController();
    syncAbortRef.current = controller;
    abortStreamRef.current = () => {
      userAbortedRef.current = true;
      controller.abort();
    };

    try {
        const result = await api.post<GenerateResult>(
        `/chapters/${targetId}/generate`,
        {
          ...chapterGenerateBody(),
          stream: false,
        },
        { signal: controller.signal }
      );
      if (userAbortedRef.current) return;
      await finishGenerate(result, targetId);
    } catch (e) {
      if (userAbortedRef.current || (e instanceof Error && e.name === "AbortError")) {
        const partial = editor?.getText() || "";
        if (partial.trim()) {
          onUpdateRef.current({ ...chapterRef.current, content: partial });
        }
        feedback.setStatus({ phase: "success", message: "已中止生成" });
        return;
      }
      const msg = e instanceof Error ? e.message : "章节生成失败";
      feedback.setStatus({
        phase: "error",
        message: priorError ? `${priorError}；${msg}` : msg,
      });
    } finally {
      endStreaming(false);
    }
  };

  const regenerateSync = async (mode: "revise" | "regenerate", priorError?: string) => {
    const targetId = chapterRef.current.id;
    const feedbackText = regenerateFeedback.trim();
    generationChapterIdRef.current = targetId;
    userAbortedRef.current = false;
    streamRawRef.current = "";
    setGeneratingAction("regenerate");
    setGenerating(true);
    isStreamingRef.current = true;
    editor?.setEditable(false);
    editor?.commands.setContent("<p></p>", false);
    feedback.setStatus({
      phase: "loading",
      message: mode === "revise" ? "AI 正在修正本章…" : "AI 正在重写本章…",
    });

    const controller = new AbortController();
    syncAbortRef.current = controller;
    abortStreamRef.current = () => {
      userAbortedRef.current = true;
      controller.abort();
    };

    try {
      const result = await api.post<GenerateResult>(
        `/chapters/${targetId}/regenerate`,
        {
          user_feedback: feedbackText,
          mode,
          temp_guidance: guidance,
          stream: false,
          word_count_min: 2500,
          word_count_max: 4000,
        },
        { signal: controller.signal }
      );
      if (userAbortedRef.current) return;
      await finishGenerate(result, targetId);
    } catch (e) {
      if (userAbortedRef.current || (e instanceof Error && e.name === "AbortError")) {
        const partial = editor?.getText() || "";
        if (partial.trim()) {
          onUpdateRef.current({ ...chapterRef.current, content: partial });
        }
        feedback.setStatus({ phase: "success", message: "已中止" });
        return;
      }
      const msg = e instanceof Error ? e.message : "章节重新生成失败";
      feedback.setStatus({
        phase: "error",
        message: priorError ? `${priorError}；${msg}` : msg,
      });
    } finally {
      endStreaming(false);
    }
  };

  const polish = async (level: string) => {
    const text = editor?.getText() || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写正文再润色" });
      return;
    }
    setPolishBusyLevel(level);
    await feedback.run(
      `正在执行 ${level.toUpperCase()} 润色…`,
      async () => {
        const result = await api.post<{ original: string; polished: string }>(`/chapters/${chapter.id}/polish`, {
          level,
          text,
        });
        setPolishDiff(result);
      },
      "润色完成，请查看下方对比并选择是否接受"
    );
    setPolishBusyLevel(null);
  };

  const acceptPolish = () => {
    if (polishDiff && editor) {
      editor.commands.setContent(`<p>${polishDiff.polished.replace(/\n\n/g, "</p><p>")}</p>`);
      onUpdateRef.current({ ...chapterRef.current, content: polishDiff.polished });
      setPolishDiff(null);
    }
  };

  const exportChapter = async (format: ExportFormat) => {
    const ch = chapterRef.current;
    const text = editor?.getText() || ch.content || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "本章正文为空，无法导出" });
      return;
    }
    setExportBusy(format);
    await feedback.run(
      `正在导出本章 ${format.toUpperCase()}…`,
      async () => {
        if (text !== ch.content) {
          const updated = await api.patch<Chapter>(`/chapters/${ch.id}`, { content: text });
          onUpdateRef.current(updated);
        }
        await api.download(
          `/chapters/${ch.id}/export?format=${format}`,
          `chapter.${format}`
        );
        return `已下载本章正文（${format.toUpperCase()}）`;
      }
    );
    setExportBusy(null);
  };

  const clearChapterContent = async () => {
    const text = editor?.getText() || chapter.content || "";
    if (!text.trim() && !(chapter.summary || "").trim()) {
      feedback.setStatus({ phase: "error", message: "本章已无正文可清空" });
      return;
    }
    const ok = window.confirm(
      "确定清空本章正文？\n\n将同时清理：章节摘要、向量记忆、生成记录、连贯性记录、本章人物状态，并解除/回退在本章埋设或回收的伏笔关联。\n\n章节标题与本章大纲将保留，便于重新写作。"
    );
    if (!ok) return;

    setClearBusy(true);
    await feedback.run(
      "正在清空本章正文并同步关联数据…",
      async () => {
        const result = await api.post<ChapterClearResult>(`/chapters/${chapter.id}/clear-content`);
        editor?.commands.setContent("");
        onUpdateRef.current(result.chapter);
        setConsistencyIssues([]);
        setQuality(null);
        setPolishDiff(null);
        onRelatedDataChanged?.();
        const n = Object.entries(result.stats)
          .filter(([k, v]) => k !== "had_body" && typeof v === "number" && v > 0)
          .map(([k, v]) => `${k}: ${v}`)
          .join("，");
        return n ? `本章正文已清空（${n}）` : "本章正文已清空";
      }
    );
    setClearBusy(false);
  };

  const syncOutlineFromContent = async () => {
    const text = editor?.getText() || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写或生成章节正文" });
      return;
    }
    setOutlineSyncBusy(true);
    await feedback.run(
      "正在根据正文同步本章大纲（锁定人物表姓名）…",
      async () => {
        const updated = await api.post<Chapter>(`/chapters/${chapter.id}/outline/sync-from-content`);
        onUpdateRef.current(updated);
        return "本章大纲已根据正文更新，人物名已与人物表对齐";
      }
    );
    setOutlineSyncBusy(false);
  };

  const runPeerReview = async () => {
    const text = editor?.getText() || chapter.content || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写或生成章节正文" });
      return;
    }
    setPeerReviewBusy(true);
    await feedback.run(
      "正在调用各评审 AI 并行打分…",
      async () => {
        const body = text !== chapter.content ? { content: text } : {};
        const report = await api.post<PeerReviewReport>(`/chapters/${chapter.id}/peer-review`, body);
        setPeerReview(report);
        return `评审完成，综合 ${report.consensus_score.toFixed(1)}（${report.reviews.filter((r) => r.ok).length}/${report.reviews.length} 家成功）`;
      }
    );
    setPeerReviewBusy(false);
  };

  const loadQuality = async () => {
    setQualityBusy(true);
    await feedback.run(
      "正在运行质量评估…",
      async () => {
        const report = await api.get<QualityReport>(`/chapters/${chapter.id}/quality-report`);
        setQuality(report);
        return `评估完成，综合得分 ${report.overall_score.toFixed(1)}`;
      }
    );
    setQualityBusy(false);
  };

  const outline = chapter.outline_snapshot as {
    core_events?: string[];
    shuangdian_type?: string;
    emotion_curve?: string[];
    conflict?: string;
    gain?: string;
    hook?: string;
  };
  const paceIssues = Array.isArray(chapter.generation_meta?.pace_issues)
    ? (chapter.generation_meta.pace_issues as PaceIssue[])
    : [];

  const streamActive = generating;
  const polishBusy = polishBusyLevel !== null;
  const consistencyBusy = consistencyAction !== null;
  const busy =
    streamActive ||
    consistencyBusy ||
    paceAction !== null ||
    polishBusy ||
    qualityBusy ||
    outlineSyncBusy ||
    titleGenBusy ||
    exportBusy !== null ||
    clearBusy ||
    peerReviewBusy;
  const hasChapterContent = Boolean((editor?.getText() || chapter.content || "").trim());
  /** 生成中仍可使用、且不会触发中止的控件（如侧栏大纲同步） */
  const sideBusy = consistencyBusy || paceAction !== null || polishBusy || qualityBusy;
  const paceMetrics = chapter.generation_meta?.pace_metrics;

  useEffect(() => {
    onGeneratingChange?.(generating);
  }, [generating, onGeneratingChange]);

  return (
    <div>
      <ActionStatusBar status={feedback.status} onDismiss={feedback.clear} />
      <div className="chapter-workspace">
      <aside className="card chapter-sidebar" style={{ fontSize: "0.85rem" }}>
        <ChapterPriorRecap chapters={chapters} current={chapter} />
        <h3 className="chapter-outline-heading">本章参考（可选）</h3>
        <p style={{ fontSize: "0.7rem", color: "var(--muted)", marginBottom: "0.35rem" }}>
          正文会优先参考本章推进卡；定稿后可「根据正文同步大纲」刷新卡片。
        </p>
        <p><strong>爽点</strong> {outline.shuangdian_type || "—"}</p>
        <p style={{ marginTop: "0.5rem" }}><strong>冲突</strong> {outline.conflict || "—"}</p>
        <p style={{ marginTop: "0.5rem" }}><strong>收益</strong> {outline.gain || "—"}</p>
        <p style={{ marginTop: "0.5rem" }}><strong>钩子</strong> {outline.hook || "—"}</p>
        <p style={{ marginTop: "0.5rem" }}><strong>情绪</strong> {(outline.emotion_curve || []).join(" → ")}</p>
        <ul style={{ marginTop: "0.5rem", paddingLeft: "1rem" }}>
          {(outline.core_events || []).map((e, i) => (
            <li key={i}>{e}</li>
          ))}
        </ul>
        <BusyButton
          type="button"
          className="btn btn-ghost"
          style={{ marginTop: "0.75rem", fontSize: "0.75rem", width: "100%" }}
          disabled={sideBusy || outlineSyncBusy}
          busy={outlineSyncBusy}
          busyLabel="同步中…"
          onClick={syncOutlineFromContent}
        >
          根据正文同步大纲
        </BusyButton>
        <p style={{ fontSize: "0.7rem", color: "var(--muted)", marginTop: "0.35rem" }}>
          以人物表姓名为准，避免大纲人名错乱
        </p>
        <h3 style={{ marginTop: "1rem", marginBottom: "0.5rem" }}>活跃伏笔</h3>
        <ul style={{ listStyle: "none" }}>
          {foreshadowings.filter((f) => f.status === "open").map((f) => (
            <li key={f.id} style={{ marginBottom: "0.35rem", color: "var(--muted)" }}>{f.description}</li>
          ))}
        </ul>
      </aside>

      <section>
        <div className="card chapter-toolbar-card">
          <div className="chapter-toolbar-title">
            逐章写作（规则引擎 V2 · 先正文后标题）
          </div>
          <p className="chapter-toolbar-desc">
            按书籍规则配置与章节推进卡生成正文；系统会结合上一章、阶段目标、人物状态和伏笔，完成后自动拟定章标题。
          </p>
          <label
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.35rem",
              fontSize: "0.78rem",
              marginBottom: "0.5rem",
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={slowBrake}
              onChange={(e) => setSlowBrake(e.target.checked)}
              disabled={streamActive}
            />
            减速模式（临时放宽推进要求，用于氛围或角色陪伴章节）
          </label>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <input
              style={{ flex: 1, minWidth: 200 }}
              placeholder="本章临时指引（如：强化对峙、补足收益、结尾留身份反转钩子）"
              value={guidance}
              onChange={(e) => setGuidance(e.target.value)}
            />
            <BusyButton type="button" className="btn btn-primary" onClick={generate} disabled={streamActive || sideBusy} busy={generating && generatingAction === "create"} busyLabel="写作中…">
              ✦ AI 写本章正文
            </BusyButton>
            <BusyButton
              type="button"
              className="btn btn-ghost"
              disabled={streamActive || sideBusy || !hasChapterContent}
              busy={titleGenBusy}
              busyLabel="生成中…"
              onClick={() => void generateTitleFromContent()}
            >
              根据正文定标题
            </BusyButton>
            {generating && (
              <button type="button" className="btn btn-ghost" style={{ color: "var(--danger)" }} onClick={abortGenerate}>
                中止生成
              </button>
            )}
          </div>
          {generating && (
            <p style={{ fontSize: "0.75rem", color: "var(--accent)", marginTop: "0.5rem" }}>
              {generatingAction === "regenerate" ? "正在根据意见输出…" : "正在输出正文…"} 已显示约{" "}
              {streamCharCount} 字
            </p>
          )}
        </div>
        <div className="card chapter-toolbar-card">
          <div className="chapter-toolbar-title">
            重新生成 / 修正
          </div>
          <textarea
            rows={3}
            style={{ width: "100%", marginBottom: "0.5rem", resize: "vertical", minHeight: 72 }}
            placeholder="填写指导意见或疑问，例如：对话太生硬；加强打脸节奏；删除与上一章重复的开场…"
            value={regenerateFeedback}
            onChange={(e) => setRegenerateFeedback(e.target.value)}
            disabled={streamActive}
          />
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
            <BusyButton
              type="button"
              className="btn btn-primary"
              disabled={streamActive || sideBusy || !hasChapterContent}
              busy={generating && generatingAction === "regenerate"}
              busyLabel="处理中…"
              onClick={() => regenerate("revise")}
            >
              根据意见修正
            </BusyButton>
            <BusyButton
              type="button"
              className="btn btn-ghost"
              disabled={streamActive || sideBusy || !hasChapterContent}
              busy={generating && generatingAction === "regenerate"}
              busyLabel="重写中…"
              onClick={() => regenerate("regenerate")}
            >
              全文重写
            </BusyButton>
          </div>
          <p style={{ fontSize: "0.7rem", color: "var(--muted)", marginTop: "0.4rem" }}>
            「修正」在现有正文上按意见改；「全文重写」按章节卡另写一版。完成后会自动执行连贯性与节奏规则检查。
          </p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.75rem", flexWrap: "wrap" }}>
          <BusyButton type="button" className="btn btn-ghost" onClick={save} disabled={busy} busy={consistencyAction === "save"} busyLabel="校验中…">
            保存并校验
          </BusyButton>
          <BusyButton
            type="button"
            className="btn btn-ghost"
            style={{ color: "var(--danger)" }}
            onClick={clearChapterContent}
            disabled={busy || (!hasChapterContent && !(chapter.summary || "").trim())}
            busy={clearBusy}
            busyLabel="清空中…"
          >
            清空本章正文
          </BusyButton>
          <BusyButton type="button" className="btn btn-ghost" onClick={() => polish("l1")} disabled={busy} busy={polishBusyLevel === "l1"} busyLabel="润色中…">
            L1润色
          </BusyButton>
          <BusyButton type="button" className="btn btn-ghost" onClick={() => polish("l2")} disabled={busy} busy={polishBusyLevel === "l2"} busyLabel="增强中…">
            L2增强
          </BusyButton>
          <BusyButton type="button" className="btn btn-ghost" onClick={() => polish("l3")} disabled={busy} busy={polishBusyLevel === "l3"} busyLabel="优化中…">
            L3爽点
          </BusyButton>
          <BusyButton type="button" className="btn btn-ghost" onClick={() => polish("l4")} disabled={busy} busy={polishBusyLevel === "l4"} busyLabel="润色中…">
            L4文风
          </BusyButton>
          <ChapterExportButtons
            compact
            hasContent={hasChapterContent}
            disabled={streamActive}
            exportBusy={exportBusy}
            onExport={exportChapter}
          />
        </div>
        <div className={`card prose-editor${generating ? " prose-editor--streaming" : ""}`}>
          <EditorContent editor={editor} />
        </div>
        {polishDiff && (
          <div className="card" style={{ marginTop: "1rem" }}>
            <h4>润色对比</h4>
            <DiffView original={polishDiff.original} polished={polishDiff.polished} />
            <div style={{ marginTop: "0.75rem", display: "flex", gap: "0.5rem" }}>
              <button type="button" className="btn btn-primary" onClick={acceptPolish}>
                接受
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => setPolishDiff(null)}>
                取消
              </button>
            </div>
          </div>
        )}
      </section>

      <aside className="card">
        <h3 className="panel-title">连贯性</h3>
        <p className="panel-subtitle">
          每章保存或 AI 生成后，对照世界观与前文摘要校验；严重问题将尝试自动修订。
        </p>
        <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem", marginBottom: "1rem" }}>
          <BusyButton
            type="button"
            className="btn btn-primary"
            style={{ width: "100%" }}
            onClick={runConsistencyCheck}
            disabled={busy}
            busy={consistencyAction === "check"}
            busyLabel="校验中…"
          >
            校验连贯性
          </BusyButton>
          <BusyButton
            type="button"
            className="btn btn-ghost"
            style={{ width: "100%" }}
            onClick={runConsistencyFix}
            disabled={busy || consistencyIssues.length === 0}
            busy={consistencyAction === "fix"}
            busyLabel="修订中…"
          >
            一键修订
          </BusyButton>
        </div>
        {chapter.generation_meta?.consistency_auto_fixed && (
          <p style={{ fontSize: "0.75rem", color: "var(--success)", marginBottom: "0.5rem" }}>
            本章已执行过自动连贯性修订
          </p>
        )}
        {consistencyIssues.length === 0 ? (
          <p style={{ fontSize: "0.8rem", color: "var(--muted)" }}>暂无问题记录</p>
        ) : (
          <ul style={{ fontSize: "0.8rem", listStyle: "none" }}>
            {consistencyIssues.map((i, idx) => (
              <li
                key={idx}
                style={{
                  marginBottom: "0.5rem",
                  padding: "0.35rem 0",
                  borderBottom: "1px solid var(--border)",
                }}
              >
                <span
                  style={{
                    color: i.severity === "block" ? "var(--danger)" : "var(--warn)",
                    fontWeight: 600,
                  }}
                >
                  [{i.severity === "block" ? "严重" : "建议"}]
                </span>{" "}
                <span style={{ color: "var(--muted)" }}>
                  {CATEGORY_LABEL[i.category] || i.category}
                </span>
                <div style={{ marginTop: "0.2rem" }}>{i.message}</div>
                {i.span_hint ? (
                  <div style={{ fontSize: "0.7rem", color: "var(--muted)", marginTop: "0.15rem" }}>
                    {i.span_hint}
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}

        <div className="chapter-side-section">
        <h3 className="panel-title">规则引擎 V2</h3>
        <p className="panel-subtitle">
          检查正文是否兑现章节卡，包括推进、冲突、爽点、钩子、对话比例和禁用项。
        </p>
        <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem", marginBottom: "0.75rem" }}>
          <BusyButton
            type="button"
            className="btn btn-primary"
            style={{ width: "100%" }}
            onClick={runPaceCheck}
            disabled={busy || !hasChapterContent}
            busy={paceAction === "check"}
            busyLabel="校验中…"
          >
            校验规则
          </BusyButton>
          <BusyButton
            type="button"
            className="btn btn-ghost"
            style={{ width: "100%" }}
            onClick={runPaceFix}
            disabled={busy || !hasChapterContent || paceIssues.length === 0}
            busy={paceAction === "fix"}
            busyLabel="修订中…"
          >
            一键修规则问题
          </BusyButton>
          <button
            type="button"
            className="btn btn-ghost"
            style={{ width: "100%", fontSize: "0.75rem" }}
            disabled={busy || paceIssues.length === 0}
            onClick={fillPaceRegenerateFeedback}
          >
            将规则建议填入重生成意见
          </button>
        </div>
        {chapter.generation_meta?.rule_engine_version ? (
          <p
            style={{
              fontSize: "0.75rem",
              color: chapter.generation_meta.pace_passed ? "var(--success)" : "var(--warn)",
              marginBottom: "0.5rem",
            }}
          >
            {chapter.generation_meta.pace_passed ? "规则检查通过" : "规则检查有待修正"}
            {typeof chapter.generation_meta.pace_repair_attempts === "number" &&
            chapter.generation_meta.pace_repair_attempts > 0
              ? `，已修 ${chapter.generation_meta.pace_repair_attempts} 次`
              : ""}
            {chapter.generation_meta.rule_engine_version
              ? ` · ${chapter.generation_meta.rule_engine_version}`
              : ""}
          </p>
        ) : (
          <p style={{ fontSize: "0.8rem", color: "var(--muted)" }}>暂无节奏检查记录</p>
        )}
        {chapter.generation_meta?.pace_auto_fixed && (
          <p style={{ fontSize: "0.75rem", color: "var(--success)", marginBottom: "0.5rem" }}>
            本章已执行过自动规则修订
          </p>
        )}
        {paceMetrics && (
          <div style={{ fontSize: "0.72rem", color: "var(--muted)", marginBottom: "0.75rem", lineHeight: 1.6 }}>
            <div>规则分：{paceMetrics.rule_score?.toFixed?.(1) ?? paceMetrics.rule_score}</div>
            <div>对话：{Math.round((paceMetrics.dialogue_ratio || 0) * 100)}% · 冲突：{paceMetrics.conflict_hits || 0} · 爽点：{paceMetrics.shuangdian_hits || 0}</div>
            <div>钩子：{paceMetrics.hook_hits || 0} · 弱推进最长：{paceMetrics.longest_flat_segment || 0} 字</div>
          </div>
        )}
        {paceIssues.length > 0 && (
          <ul style={{ fontSize: "0.8rem", listStyle: "none", marginBottom: "1rem" }}>
            {paceIssues.map((issue, idx) => (
              <li
                key={idx}
                style={{
                  marginBottom: "0.5rem",
                  padding: "0.35rem 0",
                  borderBottom: "1px solid var(--border)",
                }}
              >
                <span
                  style={{
                    color: issue.severity === "block" ? "var(--danger)" : "var(--warn)",
                    fontWeight: 600,
                  }}
                >
                  [{issue.severity === "block" ? "严重" : "建议"}]
                </span>{" "}
                <span style={{ color: "var(--muted)" }}>
                  {PACE_CATEGORY_LABEL[issue.category] || issue.category}
                </span>
                <div style={{ marginTop: "0.2rem" }}>{issue.message}</div>
                {issue.suggestion ? (
                  <div style={{ fontSize: "0.7rem", color: "var(--muted)", marginTop: "0.15rem" }}>
                    建议：{issue.suggestion}
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}

        </div>

        <div className="chapter-side-section">
        <h3 className="panel-title">多 AI 评审</h3>
        <PeerReviewPanel
          report={peerReview}
          busy={peerReviewBusy}
          disabled={busy || !hasChapterContent}
          onRun={runPeerReview}
        />

        </div>

        <div className="chapter-side-section">
        <h3 className="panel-title">质量报告</h3>
        <BusyButton
          type="button"
          className="btn btn-ghost"
          onClick={loadQuality}
          style={{ marginBottom: "0.75rem", width: "100%" }}
          disabled={busy}
          busy={qualityBusy}
          busyLabel="评估中…"
        >
          运行评估
        </BusyButton>
        {quality && (
          <>
            <p style={{ fontSize: "1.5rem", color: "var(--accent)" }}>{quality.overall_score.toFixed(1)}</p>
            <ul style={{ listStyle: "none", fontSize: "0.8rem", marginTop: "0.5rem" }}>
              {quality.dimensions.map((d) => (
                <li key={d.dimension} style={{ marginBottom: "0.35rem" }}>
                  <span style={{ color: d.passed ? "var(--success)" : "var(--warn)" }}>{d.dimension}</span>: {d.score}
                </li>
              ))}
            </ul>
            {quality.suggestions.length > 0 && (
              <p style={{ marginTop: "0.75rem", fontSize: "0.8rem", color: "var(--muted)" }}>
                {quality.suggestions.join("；")}
              </p>
            )}
          </>
        )}
        </div>
      </aside>
      </div>
    </div>
  );
}

function DiffView({ original, polished }: { original: string; polished: string }) {
  const dmp = new DiffMatchPatch();
  const diffs = dmp.diff_main(original, polished);
  dmp.diff_cleanupSemantic(diffs);
  return (
    <pre style={{ fontSize: "0.8rem", whiteSpace: "pre-wrap", maxHeight: 200, overflow: "auto" }}>
      {diffs.map(([op, text]: [number, string], i: number) => (
        <span
          key={i}
          style={{
            background: op === 1 ? "rgba(74,222,128,0.2)" : op === -1 ? "rgba(248,113,113,0.2)" : "transparent",
          }}
        >
          {text}
        </span>
      ))}
    </pre>
  );
}
