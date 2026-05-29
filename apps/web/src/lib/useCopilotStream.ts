"use client";

import { useCallback, useRef, useState } from "react";
import type { Chapter, ChapterGenerateResult } from "@webnovel/shared";
import { api, streamChapterGenerate, streamChapterRegenerate } from "@/lib/api";
import { extractPartialChapterContent } from "@/lib/streamContent";

export type CopilotIntent = "continue" | "rewrite" | "expand" | "conflict" | "compress";

export type CopilotPhase = "idle" | "streaming" | "postCheck";

function generationBody(guidance: string) {
  return {
    mode: "slow_paced" as const,
    temp_guidance: guidance,
    word_count_min: 1500,
    word_count_max: 2200,
    resolve_foreshadowing_ids: [] as string[],
  };
}

export function defaultCopilotInstruction(intent: CopilotIntent, selectedText = "") {
  if (intent === "rewrite") return `改写选中段落，保持剧情事实不变，提升节奏和情绪张力：\n${selectedText}`;
  if (intent === "expand") return `扩写选中段落，补足动作、冲突和人物反应，不改变结局：\n${selectedText}`;
  if (intent === "conflict") return "在本章接下来补一段更明确的冲突，让主角必须做出选择。";
  if (intent === "compress") return "压缩水文和重复解释，保留推进剧情所需的信息。";
  return "承接当前正文继续写，保持人物状态、伏笔和本章大纲连续。";
}

type StreamCallbacks = {
  onToken: (visible: string) => void;
  onDone: (result: Partial<ChapterGenerateResult>) => void;
  onError: (message: string) => void;
  onAbort: () => void;
};

type UseCopilotStreamArgs = {
  chapter: Chapter | null;
  draftContent: string;
  onChapterUpdated: (chapter: Chapter, content: string) => void;
  onForeshadowingsRefresh?: () => void;
};

export function useCopilotStream({
  chapter,
  draftContent,
  onChapterUpdated,
  onForeshadowingsRefresh,
}: UseCopilotStreamArgs) {
  const [phase, setPhase] = useState<CopilotPhase>("idle");
  const [instruction, setInstruction] = useState("");
  const abortRef = useRef<(() => void) | null>(null);
  const bufferRef = useRef("");

  const stop = useCallback(() => {
    abortRef.current?.();
    abortRef.current = null;
    setPhase("idle");
  }, []);

  const finishGeneration = useCallback(
    async (result: Partial<ChapterGenerateResult>) => {
      if (!chapter) return;
      const updated = await api.get<Chapter>(`/chapters/${chapter.id}`);
      const content = result.content || updated.content || draftContent;
      onChapterUpdated({ ...updated, title: result.title || updated.title }, content);
      void onForeshadowingsRefresh?.();
      setPhase("postCheck");
    },
    [chapter, draftContent, onChapterUpdated, onForeshadowingsRefresh]
  );

  const run = useCallback(
    (intent: CopilotIntent = "continue", selectedText = "", customInstruction?: string) => {
      if (!chapter || phase === "streaming") return;

      const text = (customInstruction || instruction || defaultCopilotInstruction(intent, selectedText)).trim();
      setInstruction(text);
      setPhase("streaming");
      bufferRef.current = "";

      const body = generationBody(text);
      const action = intent === "continue" && !draftContent.trim() ? "generate" : "regenerate";

      const streamCallbacks = {
        onToken: (token: string) => {
          bufferRef.current += token;
          const visible = extractPartialChapterContent(bufferRef.current);
          if (visible) onChapterUpdated(chapter, visible);
          else if (action === "generate") onChapterUpdated(chapter, bufferRef.current);
        },
        onDone: (result: Partial<ChapterGenerateResult>) => {
          void finishGeneration(result).then(() => {
            bufferRef.current = "";
            setPhase("postCheck");
          });
        },
        onError: () => {
          bufferRef.current = "";
          setPhase("idle");
        },
        onAbort: () => {
          bufferRef.current = "";
          setPhase("idle");
        },
      };

      abortRef.current =
        action === "generate"
          ? streamChapterGenerate(chapter.id, body, streamCallbacks)
          : streamChapterRegenerate(
              chapter.id,
              {
                ...body,
                user_feedback: text,
                mode: intent === "compress" ? "revise" : "regenerate",
              },
              streamCallbacks
            );
    },
    [chapter, draftContent, finishGeneration, instruction, onChapterUpdated, phase]
  );

  const acknowledgePostCheck = useCallback(() => setPhase("idle"), []);

  return {
    phase,
    generating: phase === "streaming",
    instruction,
    setInstruction,
    run,
    stop,
    acknowledgePostCheck,
  };
}
