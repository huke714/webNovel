"use client";

import { useEditor, EditorContent } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Placeholder from "@tiptap/extension-placeholder";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type {
  Chapter,
  ChapterGenerateResult,
  BeatPlan,
  ConsistencyGateReport,
  DiagnosisIssue,
  DiagnosisMetrics,
  DiagnosisFixPreviewOut,
  DiagnosisInsight,
  DiagnosisReportOut,
  Foreshadowing,
  CreatorInterpretationOut,
  PeerReviewReport,
  QualityReport,
  ScenePlan,
} from "@webnovel/shared";
import { ChapterDiagnosisPanel } from "@/components/ChapterDiagnosisPanel";
import { PeerReviewPanel } from "@/components/PeerReviewPanel";
import {
  diagnosisFromChapter,
  diagnosisResultMessage,
} from "@/lib/diagnosis";
import { api, patchChapter, patchChapterWithMeta, streamChapterGenerate, streamChapterRegenerate } from "@/lib/api";
import { extractPartialChapterContent, plainTextToEditorHtml } from "@/lib/streamContent";
import { ActionStatusBar, BusyButton, useActionFeedback } from "@/components/ActionStatus";
import {
  buildPriorChapterSummary,
  ChapterPriorRecap,
} from "@/components/ChapterPriorRecap";
import {
  ChapterForeshadowPanel,
  classifyChapterForeshadowings,
  countChapterForeshadowTouches,
} from "@/components/ChapterForeshadowPanel";
import { ChapterOutlineRefPanel } from "@/components/ChapterOutlineRefPanel";
import { ChapterExportButtons, type ExportFormat } from "@/components/ChapterExportButtons";
import DiffMatchPatch from "diff-match-patch";

type DiagnosisPhase =
  | "idle"
  | "loading_context"
  | "running_deterministic"
  | "running_llm"
  | "aggregating"
  | "completed"
  | "failed";

type ChapterClearResult = {
  chapter: Chapter;
  stats: Record<string, number>;
};

type ContextPanel = "recap" | "foreshadow" | null;

type GenerateResult = Partial<ChapterGenerateResult>;

function isHanCodePoint(codePoint: number) {
  return (
    (codePoint >= 0x3400 && codePoint <= 0x4dbf) ||
    (codePoint >= 0x4e00 && codePoint <= 0x9fff) ||
    (codePoint >= 0xf900 && codePoint <= 0xfaff) ||
    (codePoint >= 0x20000 && codePoint <= 0x2fa1f) ||
    (codePoint >= 0x30000 && codePoint <= 0x323af)
  );
}

function countHanCharacters(text: string) {
  let count = 0;
  for (const char of text) {
    const codePoint = char.codePointAt(0);
    if (codePoint && isHanCodePoint(codePoint)) {
      count += 1;
    }
  }
  return count;
}

type Props = {
  chapter: Chapter;
  chapters: Chapter[];
  foreshadowings: Foreshadowing[];
  onUpdate: (ch: Chapter) => void;
  onGeneratingChange?: (generating: boolean) => void;
  /** 清空正文后刷新伏笔、人物状态等侧栏数据 */
  onRelatedDataChanged?: () => void;
};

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
  const initialDiag = diagnosisFromChapter(chapter);
  const [diagnosisIssues, setDiagnosisIssues] = useState<DiagnosisIssue[]>(initialDiag.issues);
  const [diagnosisMetrics, setDiagnosisMetrics] = useState<DiagnosisMetrics | null>(
    initialDiag.metrics
  );
  const [diagnosisScore, setDiagnosisScore] = useState<number | null>(initialDiag.score);
  const [diagnosisSummary, setDiagnosisSummary] = useState(initialDiag.summary);
  const [diagnosisInsights, setDiagnosisInsights] = useState<DiagnosisInsight[]>(
    initialDiag.insights
  );
  const [rulePackLabel, setRulePackLabel] = useState(initialDiag.rulePackLabel);
  const [diagnosisPhase, setDiagnosisPhase] = useState<DiagnosisPhase>("idle");
  const [fixPreview, setFixPreview] = useState<DiagnosisFixPreviewOut | null>(null);
  const [fixPreviewIssueId, setFixPreviewIssueId] = useState<string | null>(null);
  const [polishBusyLevel, setPolishBusyLevel] = useState<string | null>(null);
  const [diagnosisAction, setDiagnosisAction] = useState<"save" | "save_ref" | "run" | "fix" | null>(null);
  const [nseRecoveryMessage, setNseRecoveryMessage] = useState("");
  const [nseRecoveryBusy, setNseRecoveryBusy] = useState<"scene" | "beat" | "gate" | null>(null);
  const lastDiagnosedContentRef = useRef("");
  const [qualityBusy, setQualityBusy] = useState(false);
  const [outlineSyncBusy, setOutlineSyncBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState<ExportFormat | null>(null);
  const [clearBusy, setClearBusy] = useState(false);
  const [peerReview, setPeerReview] = useState<PeerReviewReport | null>(null);
  const [peerReviewBusy, setPeerReviewBusy] = useState(false);
  const [creatorInterpretation, setCreatorInterpretation] = useState("");
  const [creatorSynthesizeBusy, setCreatorSynthesizeBusy] = useState(false);
  const [creatorSynthesizeMeta, setCreatorSynthesizeMeta] = useState("");
  const [contextPanel, setContextPanel] = useState<ContextPanel>(null);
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
    const d = diagnosisFromChapter(chapter);
    setDiagnosisIssues(d.issues);
    setDiagnosisMetrics(d.metrics);
    setDiagnosisScore(d.score);
    setDiagnosisSummary(d.summary);
    setDiagnosisInsights(d.insights);
    setRulePackLabel(d.rulePackLabel);
  }, [chapter.id, chapter.content, chapter.generation_meta, editor]);

  useEffect(() => {
    setPeerReview(null);
    setCreatorInterpretation("");
    setCreatorSynthesizeMeta("");
  }, [chapter.id]);

  const applyDiagnosisFromChapter = useCallback((ch: Chapter) => {
    const d = diagnosisFromChapter(ch);
    setDiagnosisIssues(d.issues);
    setDiagnosisMetrics(d.metrics);
    setDiagnosisScore(d.score);
    setDiagnosisSummary(d.summary);
    setDiagnosisInsights(d.insights);
    setRulePackLabel(d.rulePackLabel);
    setDiagnosisPhase(d.issues.length || d.summary ? "completed" : "idle");
  }, []);

  const applyChapter = useCallback(
    (ch: Chapter, contentOverride?: string) => {
      const content = contentOverride ?? ch.content;
      onUpdate({ ...ch, content });
      applyDiagnosisFromChapter(ch);
      if (editor && content) {
        editor.commands.setContent(`<p>${content.replace(/\n\n/g, "</p><p>").replace(/\n/g, "<br>")}</p>`);
      }
    },
    [editor, onUpdate, applyDiagnosisFromChapter]
  );

  const reloadChapter = async (chapterId = chapterRef.current.id) =>
    api.get<Chapter>(`/chapters/${chapterId}`);

  const applyDiagnosisReport = (report: DiagnosisReportOut, updated: Chapter, content?: string) => {
    if (content) {
      applyChapter(updated, content);
    } else {
      applyChapter(updated);
    }
    setDiagnosisIssues(report.issues);
    setDiagnosisMetrics(report.metrics);
    setDiagnosisScore(report.score);
    setDiagnosisSummary(report.summary);
    setDiagnosisInsights(report.insights || []);
    setRulePackLabel(report.rule_pack_label || "");
    setDiagnosisPhase("completed");
    lastDiagnosedContentRef.current = editor?.getText() || updated.content || "";
  };

  const runLocalFixPreview = async (issueId: string) => {
    setFixPreviewIssueId(issueId);
    await feedback.run(
      "正在生成局部修复预览…",
      async () => {
        const preview = await api.post<DiagnosisFixPreviewOut>(
          `/chapters/${chapter.id}/diagnosis/fix-preview`,
          { issue_id: issueId }
        );
        setFixPreview(preview);
        return preview.change_summary || "已生成修复预览，请确认后采纳。";
      }
    );
    setFixPreviewIssueId(null);
  };

  const acceptLocalFix = async () => {
    if (!fixPreview) return;
    await feedback.run(
      "正在应用局部修复…",
      async () => {
        const report = await api.post<DiagnosisReportOut>(
          `/chapters/${chapter.id}/diagnosis/fix-apply`,
          {
            issue_id: fixPreview.issue_id,
            chapter_after: fixPreview.chapter_after,
          }
        );
        const updated = await reloadChapter();
        applyDiagnosisReport(report, updated, report.content || fixPreview.chapter_after);
        setFixPreview(null);
        return "局部修复已写入正文";
      }
    );
  };

  const runDiagnosis = async () => {
    const text = editor?.getText() || "";
    if (!text.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写或生成章节正文" });
      return;
    }
    setDiagnosisAction("run");
    setDiagnosisPhase("loading_context");
    await feedback.run(
      "正在运行 AI 章节诊断…",
      async () => {
        setDiagnosisPhase("running_deterministic");
        await new Promise((r) => setTimeout(r, 120));
        setDiagnosisPhase("running_llm");
        const report = await api.post<DiagnosisReportOut>(
          `/chapters/${chapter.id}/diagnosis/run?slow_brake=${slowBrake}`
        );
        setDiagnosisPhase("aggregating");
        const updated = await reloadChapter();
        applyDiagnosisReport(report, updated);
        return diagnosisResultMessage(report.issues);
      }
    );
    setDiagnosisAction(null);
  };

  const runDiagnosisFix = async () => {
    const text = editor?.getText() || "";
    if (!text.trim()) return;
    setDiagnosisAction("fix");
    await feedback.run(
      "正在修复严重诊断项…",
      async () => {
        const report = await api.post<DiagnosisReportOut>(
          `/chapters/${chapter.id}/diagnosis/fix`,
          { severity_filter: "error", auto_apply: true, issue_ids: [] }
        );
        const updated = await reloadChapter();
        applyDiagnosisReport(report, updated, report.content || undefined);
        if (!report.auto_fixed && report.has_blocking) {
          throw new Error("未能自动修复，请根据诊断列表手动修改。");
        }
        return diagnosisResultMessage(report.issues, report.auto_fixed);
      }
    );
    setDiagnosisAction(null);
  };

  const fillDiagnosisRegenerateFeedback = () => {
    const suggestions = diagnosisIssues
      .filter((i) => i.severity !== "info")
      .map((issue) => issue.suggestion || issue.message)
      .filter(Boolean)
      .join("；");
    if (!suggestions) return;
    setRegenerateFeedback(`按章节诊断修正：${suggestions}`);
    feedback.setStatus({ phase: "success", message: "已把诊断建议填入重生成意见" });
  };

  const saveOnly = useCallback(async () => {
    const content = editor?.getText() || "";
    if (!content.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写章节正文" });
      return;
    }
    setDiagnosisAction("save_ref");
    await feedback.run(
      "正在保存并生成本章摘要与大纲（供后续章节参考）…",
      async () => {
        const ch = chapterRef.current;
        const res = await patchChapterWithMeta(
          ch.id,
          { title: ch.title, content },
          { sync_reference: true }
        );
        applyChapter(res.chapter);
        return res.reference_sync?.message || "已保存";
      }
    );
    setDiagnosisAction(null);
  }, [editor, applyChapter, feedback]);

  const saveWithDiagnosis = useCallback(async () => {
    const content = editor?.getText() || "";
    if (!content.trim()) {
      feedback.setStatus({ phase: "error", message: "请先撰写章节正文" });
      return;
    }
    setDiagnosisAction("save");
    setDiagnosisPhase("loading_context");
    await feedback.run(
      "正在保存并运行章节诊断…",
      async () => {
        const ch = chapterRef.current;
        const updated = await patchChapter(
          ch.id,
          { title: ch.title, content },
          { check_consistency: true }
        );
        applyChapter(updated);
        lastDiagnosedContentRef.current = content;
        const d = diagnosisFromChapter(updated);
        setDiagnosisIssues(d.issues);
        setDiagnosisMetrics(d.metrics);
        setDiagnosisScore(d.score);
        setDiagnosisSummary(d.summary);
        setDiagnosisInsights(d.insights);
        setRulePackLabel(d.rulePackLabel);
        setDiagnosisPhase("completed");
        return d.issues.length === 0
          ? "已保存，章节诊断通过。"
          : diagnosisResultMessage(d.issues);
      }
    );
    setDiagnosisAction(null);
  }, [editor, applyChapter, feedback]);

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
    const d = diagnosisFromChapter(updated);
    if (result.diagnosis_issues?.length) {
      setDiagnosisIssues(result.diagnosis_issues);
      setDiagnosisMetrics(result.diagnosis_metrics ?? d.metrics);
      setDiagnosisScore(result.diagnosis_score ?? d.score);
    } else {
      setDiagnosisIssues(d.issues);
      setDiagnosisMetrics(d.metrics);
      setDiagnosisScore(d.score);
    }
    setDiagnosisSummary(d.summary);
    setDiagnosisPhase("completed");
    lastDiagnosedContentRef.current = content;
    const issues = result.diagnosis_issues?.length
      ? result.diagnosis_issues
      : d.issues;
    feedback.setStatus({
      phase: "success",
      message: diagnosisResultMessage(
        issues,
        result.diagnosis_auto_fixed ?? result.consistency_auto_fixed
      ),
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

  const noteNseGateError = (message: string) => {
    if (message.includes("Narrative State Gate") || message.includes("NSE") || message.includes("Gate 阻断")) {
      setNseRecoveryMessage(message);
    }
  };

  const recoverNsePlan = async (step: "scene" | "beat" | "gate") => {
    const targetId = chapterRef.current.id;
    setNseRecoveryBusy(step);
    try {
      if (step === "scene") {
        await api.post<ScenePlan>(`/chapters/${targetId}/scene-plan/rebuild`);
        feedback.setStatus({ phase: "success", message: "Scene 已重规划，请继续重规划 Beat 或运行 Gate" });
      } else if (step === "beat") {
        await api.post<BeatPlan>(`/chapters/${targetId}/beat-plan/rebuild`);
        feedback.setStatus({ phase: "success", message: "Beat 已重规划，请运行 Gate 验证" });
      } else {
        const report = await api.post<ConsistencyGateReport>(`/chapters/${targetId}/consistency-gate/run`);
        const issues = Array.isArray(report.report_data.issues) ? report.report_data.issues.length : 0;
        feedback.setStatus({
          phase: report.status === "blocking" ? "error" : "success",
          message: report.status === "blocking" ? `Gate 仍有 ${issues} 个问题` : "Gate 已通过，可以重试生成",
        });
        if (report.status !== "blocking") setNseRecoveryMessage("");
      }
      onRelatedDataChanged?.();
    } catch (e) {
      feedback.setStatus({ phase: "error", message: e instanceof Error ? e.message : "NSE 恢复操作失败" });
    } finally {
      setNseRecoveryBusy(null);
    }
  };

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
      noteNseGateError(priorError ? `${priorError}；${msg}` : msg);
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
      noteNseGateError(priorError ? `${priorError}；${msg}` : msg);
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
          const updated = await patchChapter(ch.id, { content: text });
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
      "确定清空本章正文？\n\n将同时清理：章节摘要、向量记忆、生成记录、章节诊断记录、本章人物状态，并解除/回退在本章埋设或回收的伏笔关联。\n\n章节标题与本章大纲将保留，便于重新写作。"
    );
    if (!ok) return;

    setClearBusy(true);
    await feedback.run(
      "正在清空本章正文并同步关联数据…",
      async () => {
        const result = await api.post<ChapterClearResult>(`/chapters/${chapter.id}/clear-content`);
        editor?.commands.setContent("");
        onUpdateRef.current(result.chapter);
        setDiagnosisIssues([]);
        setDiagnosisMetrics(null);
        setDiagnosisScore(null);
        setDiagnosisSummary("");
        setDiagnosisInsights([]);
        setRulePackLabel("");
        setFixPreview(null);
        setDiagnosisPhase("idle");
        lastDiagnosedContentRef.current = "";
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
        setCreatorInterpretation("");
        setCreatorSynthesizeMeta("");
        return `评审完成，综合 ${report.consensus_score.toFixed(1)}（${report.reviews.filter((r) => r.ok).length}/${report.reviews.length} 家成功）`;
      }
    );
    setPeerReviewBusy(false);
  };

  const runCreatorSynthesis = async () => {
    if (!peerReview) {
      feedback.setStatus({ phase: "error", message: "请先完成连续性联合评审" });
      return;
    }
    if (!peerReview.reviews.some((r) => r.ok)) {
      feedback.setStatus({ phase: "error", message: "评审均未成功，无法生成主创理解" });
      return;
    }
    const text = editor?.getText() || chapter.content || "";
    setCreatorSynthesizeBusy(true);
    await feedback.run(
      "主创作模型正在理解各评审意见…",
      async () => {
        const body: { report: PeerReviewReport; content?: string } = { report: peerReview };
        if (text.trim() && text !== chapter.content) {
          body.content = text;
        }
        const out = await api.post<CreatorInterpretationOut>(
          `/chapters/${chapter.id}/peer-review/synthesize`,
          body
        );
        setCreatorInterpretation(out.interpretation);
        setCreatorSynthesizeMeta(
          out.provider ? `由 ${out.provider}${out.model ? ` / ${out.model}` : ""} 生成` : ""
        );
        return "主创理解已生成，可手动修改后填入重生成意见";
      }
    );
    setCreatorSynthesizeBusy(false);
  };

  const fillPeerReviewRegenerateFeedback = () => {
    const text = creatorInterpretation.trim();
    if (!text) {
      feedback.setStatus({ phase: "error", message: "请先生成或填写主创理解" });
      return;
    }
    setRegenerateFeedback(`按连续性联合评审（主创理解）改稿：\n${text}`);
    feedback.setStatus({ phase: "success", message: "已把主创理解填入重生成意见，可在「修订本章」中修正或重写" });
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
  const editorText = editor?.getText() || chapter.content || "";
  const chapterHanCharCount = countHanCharacters(editorText);
  const contentStale =
    Boolean(lastDiagnosedContentRef.current) &&
    lastDiagnosedContentRef.current !== editorText.trim();

  const streamActive = generating;
  const polishBusy = polishBusyLevel !== null;
  const diagnosisBusy = diagnosisAction !== null;
  const busy =
    streamActive ||
    diagnosisBusy ||
    diagnosisAction === "save_ref" ||
    polishBusy ||
    qualityBusy ||
    outlineSyncBusy ||
    titleGenBusy ||
    exportBusy !== null ||
    clearBusy ||
    peerReviewBusy ||
    creatorSynthesizeBusy;
  const hasChapterContent = Boolean(editorText.trim());
  /** 生成中仍可使用、且不会触发中止的控件（如侧栏大纲同步） */
  const sideBusy = diagnosisBusy || polishBusy || qualityBusy;

  const priorChapterSummary = useMemo(
    () => buildPriorChapterSummary(chapters, chapter, true),
    [chapters, chapter]
  );
  const foreshadowBuckets = useMemo(
    () => classifyChapterForeshadowings(foreshadowings, chapter, chapters),
    [foreshadowings, chapter, chapters]
  );
  const chapterForeshadowCount = countChapterForeshadowTouches(foreshadowBuckets);

  const toggleContext = (panel: NonNullable<ContextPanel>) => {
    setContextPanel((prev) => (prev === panel ? null : panel));
  };
  const closeContext = () => setContextPanel(null);

  const progressHint = useMemo(() => {
    const parts = [outline.conflict, outline.hook, outline.shuangdian_type].filter(Boolean);
    return parts.length ? parts.join(" · ") : "展开查看爽点、冲突与情节点";
  }, [outline.conflict, outline.hook, outline.shuangdian_type]);

  const contextPanelTitle =
    contextPanel === "recap" ? "前章摘要" : contextPanel === "foreshadow" ? "本章伏笔" : "";

  useEffect(() => {
    onGeneratingChange?.(generating);
  }, [generating, onGeneratingChange]);

  return (
    <div>
      <ActionStatusBar status={feedback.status} onDismiss={feedback.clear} />
      {nseRecoveryMessage ? (
        <section className="card" style={{ marginBottom: "0.75rem", borderColor: "var(--danger)" }}>
          <h3 className="panel-title">Narrative State Gate 阻断</h3>
          <p className="panel-subtitle">{nseRecoveryMessage}</p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
            <BusyButton
              className="btn btn-ghost"
              busy={nseRecoveryBusy === "scene"}
              disabled={!!nseRecoveryBusy}
              onClick={() => void recoverNsePlan("scene")}
            >
              重规划 Scene
            </BusyButton>
            <BusyButton
              className="btn btn-ghost"
              busy={nseRecoveryBusy === "beat"}
              disabled={!!nseRecoveryBusy}
              onClick={() => void recoverNsePlan("beat")}
            >
              重规划 Beat
            </BusyButton>
            <BusyButton
              className="btn btn-primary"
              busy={nseRecoveryBusy === "gate"}
              disabled={!!nseRecoveryBusy}
              onClick={() => void recoverNsePlan("gate")}
            >
              重新运行 Gate
            </BusyButton>
            <button type="button" className="btn btn-ghost" onClick={() => setNseRecoveryMessage("")}>
              收起
            </button>
          </div>
        </section>
      ) : null}
      <div className="chapter-workspace">
        <section className="chapter-main">
          <nav className="chapter-context-bar" aria-label="查阅">
            <button
              type="button"
              className={`chapter-context-chip${contextPanel === "recap" ? " is-active" : ""}`}
              onClick={() => toggleContext("recap")}
            >
              前章摘要
              {priorChapterSummary ? (
                <span className="chapter-context-chip-count">1</span>
              ) : null}
            </button>
            <button
              type="button"
              className={`chapter-context-chip${contextPanel === "foreshadow" ? " is-active" : ""}`}
              onClick={() => toggleContext("foreshadow")}
            >
              本章伏笔
              {chapterForeshadowCount > 0 ? (
                <span className="chapter-context-chip-count">{chapterForeshadowCount}</span>
              ) : null}
            </button>
          </nav>

          {contextPanel ? (
            <section className="chapter-context-inline" aria-label={contextPanelTitle}>
              <header className="chapter-context-inline-head">
                <h3 className="chapter-context-inline-title">{contextPanelTitle}</h3>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={closeContext}
                >
                  收起
                </button>
              </header>
              <div className="chapter-context-inline-body ui-scroll">
                {contextPanel === "recap" ? (
                  <ChapterPriorRecap chapters={chapters} current={chapter} expanded />
                ) : null}
                {contextPanel === "foreshadow" ? (
                  <ChapterForeshadowPanel
                    chapter={chapter}
                    chapters={chapters}
                    foreshadowings={foreshadowings}
                  />
                ) : null}
              </div>
            </section>
          ) : null}

          <div className="chapter-main-body">
            <details className="chapter-progress-fold">
              <summary className="chapter-progress-fold-summary">
                <span className="chapter-progress-fold-label">本章推进卡</span>
                <span className="chapter-progress-fold-hint">{progressHint}</span>
              </summary>
              <div className="chapter-progress-fold-body">
                <ChapterOutlineRefPanel
                  chapter={chapter}
                  outline={outline}
                  variant="inline"
                  onSyncOutline={syncOutlineFromContent}
                  syncBusy={outlineSyncBusy}
                  syncDisabled={sideBusy || outlineSyncBusy}
                />
              </div>
            </details>

            <div className="chapter-write-stack">
        <div className="card chapter-write-panel">
          <header className="chapter-write-header">
            <div className="chapter-write-heading">
              <h2 className="chapter-write-title">逐章写作</h2>
              <span className="chapter-write-badge">先正文 · 后标题</span>
            </div>
            <details className="chapter-write-help">
              <summary>生成说明</summary>
              <p>
                按书籍规则与章节推进卡生成正文，结合上一章、阶段目标、人物状态与伏笔；完成后可自动拟定标题。
                保存时会写入摘要并同步大纲记忆；「保存并诊断」额外运行 AI 章节检查。
              </p>
            </details>
          </header>

          {generating ? (
            <div className="chapter-stream-banner" role="status">
              <span className="chapter-stream-pulse" aria-hidden />
              <span>
                {generatingAction === "regenerate" ? "正在根据意见输出" : "正在输出正文"}
                <strong> · 已显示约 {streamCharCount} 字</strong>
              </span>
              <button type="button" className="btn btn-ghost btn-sm chapter-stream-abort" onClick={abortGenerate}>
                中止
              </button>
            </div>
          ) : null}

          <div className="chapter-write-primary">
            <div className="chapter-write-cta">
              <BusyButton
                type="button"
                className="btn btn-primary btn-lg chapter-write-generate"
                onClick={generate}
                disabled={streamActive || sideBusy}
                busy={generating && generatingAction === "create"}
                busyLabel="写作中…"
              >
                AI 写本章正文
              </BusyButton>
              <BusyButton
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={streamActive || sideBusy || !hasChapterContent}
                busy={titleGenBusy}
                busyLabel="生成中…"
                onClick={() => void generateTitleFromContent()}
              >
                根据正文定标题
              </BusyButton>
            </div>
            <div className="chapter-write-options">
              <label className="chapter-toggle-pill" title="临时放宽推进节奏，适合氛围章或角色陪伴章">
                <input
                  type="checkbox"
                  checked={slowBrake}
                  onChange={(e) => setSlowBrake(e.target.checked)}
                  disabled={streamActive}
                />
                <span>减速模式</span>
              </label>
              <label className="chapter-guidance-field">
                <span className="chapter-guidance-label">本章临时指引</span>
                <input
                  type="text"
                  placeholder="例：强化对峙、补足收益、结尾留身份反转"
                  value={guidance}
                  onChange={(e) => setGuidance(e.target.value)}
                  disabled={streamActive}
                />
              </label>
            </div>
          </div>

          <details
            className={`chapter-write-revise-block${!hasChapterContent ? " is-disabled" : ""}`}
          >
            <summary className="chapter-write-revise-summary">
              <span className="chapter-write-section-title">修订本章</span>
              <span className="chapter-write-section-hint">按意见修正或全文重写</span>
            </summary>
            <div className="chapter-write-revise-body">
              <textarea
                className="chapter-revise-input"
                rows={3}
                placeholder="填写修改意见，如：对话太生硬；加强打脸节奏；删去与上章重复的开场…"
                value={regenerateFeedback}
                onChange={(e) => setRegenerateFeedback(e.target.value)}
                disabled={streamActive || !hasChapterContent}
              />
              <div className="chapter-revise-actions">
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
            </div>
          </details>
        </div>

        <footer className="card chapter-write-footer">
          <div className="chapter-write-footer-group">
            <span className="chapter-footer-label">保存</span>
            <div className="chapter-footer-actions">
              <BusyButton
                type="button"
                className="btn btn-primary"
                onClick={saveOnly}
                disabled={busy || !hasChapterContent}
                busy={diagnosisAction === "save_ref"}
                busyLabel="同步中…"
              >
                仅保存
              </BusyButton>
              <BusyButton
                type="button"
                className="btn btn-ghost"
                onClick={saveWithDiagnosis}
                disabled={busy || !hasChapterContent}
                busy={diagnosisAction === "save"}
                busyLabel="诊断中…"
              >
                保存并诊断
              </BusyButton>
            </div>
          </div>
          <div className="chapter-write-footer-group chapter-write-footer-polish">
            <span className="chapter-footer-label">润色</span>
            <div className="chapter-polish-chips">
              <BusyButton
                type="button"
                className="btn btn-ghost btn-chip"
                title="L1 语句润色"
                onClick={() => polish("l1")}
                disabled={busy}
                busy={polishBusyLevel === "l1"}
                busyLabel="…"
              >
                L1
              </BusyButton>
              <BusyButton
                type="button"
                className="btn btn-ghost btn-chip"
                title="L2 情节增强"
                onClick={() => polish("l2")}
                disabled={busy}
                busy={polishBusyLevel === "l2"}
                busyLabel="…"
              >
                L2
              </BusyButton>
              <BusyButton
                type="button"
                className="btn btn-ghost btn-chip"
                title="L3 爽点优化"
                onClick={() => polish("l3")}
                disabled={busy}
                busy={polishBusyLevel === "l3"}
                busyLabel="…"
              >
                L3
              </BusyButton>
              <BusyButton
                type="button"
                className="btn btn-ghost btn-chip"
                title="L4 文风统一"
                onClick={() => polish("l4")}
                disabled={busy}
                busy={polishBusyLevel === "l4"}
                busyLabel="…"
              >
                L4
              </BusyButton>
            </div>
          </div>
          <div className="chapter-write-footer-group chapter-write-footer-end">
            <BusyButton
              type="button"
              className="btn btn-ghost btn-danger-ghost"
              onClick={clearChapterContent}
              disabled={busy || (!hasChapterContent && !(chapter.summary || "").trim())}
              busy={clearBusy}
              busyLabel="清空中…"
            >
              清空正文
            </BusyButton>
            <ChapterExportButtons
              compact
              hasContent={hasChapterContent}
              disabled={streamActive}
              exportBusy={exportBusy}
              onExport={exportChapter}
            />
          </div>
        </footer>

            <div
              className={`card prose-editor chapter-editor-surface${generating ? " prose-editor--streaming" : ""}`}
            >
              <EditorContent editor={editor} />
              <div className="chapter-editor-word-count">
                本章 {chapterHanCharCount.toLocaleString("zh-CN")} 汉字
              </div>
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
        {fixPreview && (
          <div className="card" style={{ marginTop: "1rem" }}>
            <h4>局部修复预览</h4>
            {fixPreview.change_summary ? (
              <p style={{ fontSize: "0.8rem", color: "var(--muted)", marginBottom: "0.5rem" }}>
                {fixPreview.change_summary}
              </p>
            ) : null}
            <DiffView original={fixPreview.original_span} polished={fixPreview.proposed_span} />
            <div style={{ marginTop: "0.75rem", display: "flex", gap: "0.5rem" }}>
              <button type="button" className="btn btn-primary" onClick={acceptLocalFix}>
                采纳修复
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => setFixPreview(null)}>
                取消
              </button>
            </div>
          </div>
        )}
            </div>
          </div>
        </section>

        <aside className="card chapter-tools-aside ui-scroll" aria-label="章节诊断与评审">
            <ChapterDiagnosisTools
              chapter={chapter}
              diagnosisIssues={diagnosisIssues}
              diagnosisMetrics={diagnosisMetrics}
              diagnosisScore={diagnosisScore}
              diagnosisSummary={diagnosisSummary}
              diagnosisInsights={diagnosisInsights}
              rulePackLabel={rulePackLabel}
              diagnosisPhase={diagnosisPhase}
              slowBrake={slowBrake}
              onSlowBrakeChange={setSlowBrake}
              busy={busy}
              diagnosisAction={diagnosisAction}
              hasChapterContent={hasChapterContent}
              runDiagnosis={runDiagnosis}
              runDiagnosisFix={runDiagnosisFix}
              fillDiagnosisRegenerateFeedback={fillDiagnosisRegenerateFeedback}
              runLocalFixPreview={runLocalFixPreview}
              fixPreviewIssueId={fixPreviewIssueId}
              contentStale={contentStale}
              peerReview={peerReview}
              peerReviewBusy={peerReviewBusy}
              runPeerReview={runPeerReview}
              creatorInterpretation={creatorInterpretation}
              onCreatorInterpretationChange={setCreatorInterpretation}
              creatorSynthesizeBusy={creatorSynthesizeBusy}
              runCreatorSynthesis={runCreatorSynthesis}
              fillPeerReviewRegenerateFeedback={fillPeerReviewRegenerateFeedback}
              creatorSynthesizeMeta={creatorSynthesizeMeta}
              loadQuality={loadQuality}
              qualityBusy={qualityBusy}
              quality={quality}
            />
        </aside>
      </div>
    </div>
  );
}

type ChapterDiagnosisToolsProps = {
  chapter: Chapter;
  diagnosisIssues: DiagnosisIssue[];
  diagnosisMetrics: DiagnosisMetrics | null;
  diagnosisScore: number | null;
  diagnosisSummary: string;
  diagnosisInsights: DiagnosisInsight[];
  rulePackLabel: string;
  diagnosisPhase: DiagnosisPhase;
  slowBrake: boolean;
  onSlowBrakeChange: (v: boolean) => void;
  busy: boolean;
  diagnosisAction: "save" | "save_ref" | "run" | "fix" | null;
  hasChapterContent: boolean;
  runDiagnosis: () => void;
  runDiagnosisFix: () => void;
  fillDiagnosisRegenerateFeedback: () => void;
  runLocalFixPreview: (issueId: string) => void | Promise<void>;
  fixPreviewIssueId: string | null;
  contentStale: boolean;
  peerReview: PeerReviewReport | null;
  peerReviewBusy: boolean;
  runPeerReview: () => void;
  creatorInterpretation: string;
  onCreatorInterpretationChange: (v: string) => void;
  creatorSynthesizeBusy: boolean;
  runCreatorSynthesis: () => void;
  fillPeerReviewRegenerateFeedback: () => void;
  creatorSynthesizeMeta: string;
  loadQuality: () => void;
  qualityBusy: boolean;
  quality: QualityReport | null;
};

function ChapterDiagnosisTools({
  chapter,
  diagnosisIssues,
  diagnosisMetrics,
  diagnosisScore,
  diagnosisSummary,
  diagnosisInsights,
  rulePackLabel,
  diagnosisPhase,
  slowBrake,
  onSlowBrakeChange,
  busy,
  diagnosisAction,
  hasChapterContent,
  runDiagnosis,
  runDiagnosisFix,
  fillDiagnosisRegenerateFeedback,
  runLocalFixPreview,
  fixPreviewIssueId,
  contentStale,
  peerReview,
  peerReviewBusy,
  runPeerReview,
  creatorInterpretation,
  onCreatorInterpretationChange,
  creatorSynthesizeBusy,
  runCreatorSynthesis,
  fillPeerReviewRegenerateFeedback,
  creatorSynthesizeMeta,
  loadQuality,
  qualityBusy,
  quality,
}: ChapterDiagnosisToolsProps) {
  return (
    <div className="chapter-tools-aside-inner">
      <ChapterDiagnosisPanel
        chapter={chapter}
        issues={diagnosisIssues}
        metrics={diagnosisMetrics}
        score={diagnosisScore}
        summary={diagnosisSummary}
        insights={diagnosisInsights}
        rulePackLabel={rulePackLabel}
        phase={diagnosisPhase}
        slowBrake={slowBrake}
        onSlowBrakeChange={onSlowBrakeChange}
        busy={busy}
        runBusy={diagnosisAction === "run"}
        fixBusy={diagnosisAction === "fix"}
        saveBusy={diagnosisAction === "save"}
        hasContent={hasChapterContent}
        disabled={busy}
        onRun={runDiagnosis}
        onFixErrors={runDiagnosisFix}
        onFillRegenerate={fillDiagnosisRegenerateFeedback}
        onFixIssue={runLocalFixPreview}
        fixPreviewIssueId={fixPreviewIssueId}
        contentStale={contentStale}
      />
      <div className="chapter-side-section">
        <h3 className="panel-title">连续性联合评审</h3>
        <PeerReviewPanel
          report={peerReview}
          busy={peerReviewBusy}
          disabled={busy || !hasChapterContent}
          onRun={runPeerReview}
          creatorInterpretation={creatorInterpretation}
          onCreatorInterpretationChange={onCreatorInterpretationChange}
          synthesizeBusy={creatorSynthesizeBusy}
          onSynthesize={runCreatorSynthesis}
          onFillRegenerate={fillPeerReviewRegenerateFeedback}
          synthesizeMeta={creatorSynthesizeMeta}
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
        {quality ? (
          <>
            <p style={{ fontSize: "1.5rem", color: "var(--accent)" }}>
              {quality.overall_score.toFixed(1)}
            </p>
            <ul style={{ listStyle: "none", fontSize: "0.85rem", marginTop: "0.5rem" }}>
              {quality.dimensions.map((d) => (
                <li key={d.dimension} style={{ marginBottom: "0.35rem" }}>
                  <span style={{ color: d.passed ? "var(--success)" : "var(--warn)" }}>
                    {d.dimension}
                  </span>
                  : {d.score}
                </li>
              ))}
            </ul>
            {quality.suggestions.length > 0 ? (
              <p style={{ marginTop: "0.75rem", fontSize: "0.85rem", color: "var(--muted)" }}>
                {quality.suggestions.join("；")}
              </p>
            ) : null}
          </>
        ) : null}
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
