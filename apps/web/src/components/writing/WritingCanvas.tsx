"use client";

import { useEffect, useMemo, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Placeholder from "@tiptap/extension-placeholder";
import type { Chapter } from "@webnovel/shared";
import { FloatingToolbar, type PolishLevel } from "@/components/writing/FloatingToolbar";
import { plainTextToEditorHtml } from "@/lib/streamContent";

type Props = {
  chapter: Chapter;
  value: string;
  disabled?: boolean;
  streaming?: boolean;
  zenMode?: boolean;
  onChange: (text: string) => void;
  onTitleChange?: (title: string) => void | Promise<void>;
  onRewriteSelection: (text: string) => void;
  onExpandSelection: (text: string) => void;
  onPolishSelection: (level: PolishLevel, text: string) => void;
  onOpenDiagnosis: () => void;
  onFocusChange?: (focused: boolean) => void;
  /** When set, attempts to select matching text in the editor (e.g. from diagnosis). */
  highlightQuery?: string | null;
  onHighlightConsumed?: () => void;
};

export function WritingCanvas({
  chapter,
  value,
  disabled,
  streaming,
  zenMode,
  onChange,
  onTitleChange,
  onRewriteSelection,
  onExpandSelection,
  onPolishSelection,
  onOpenDiagnosis,
  onFocusChange,
  highlightQuery,
  onHighlightConsumed,
}: Props) {
  const [selectedText, setSelectedText] = useState("");
  const [titleDraft, setTitleDraft] = useState(chapter.title || "");
  const titleFocusedRef = useRef(false);
  const streamingRef = useRef(Boolean(streaming));
  const onChangeRef = useRef(onChange);
  const chapterIdRef = useRef(chapter.id);
  const syncedValueRef = useRef({ chapterId: chapter.id, value });

  streamingRef.current = Boolean(streaming);
  onChangeRef.current = onChange;
  chapterIdRef.current = chapter.id;

  const editor = useEditor(
    {
      immediatelyRender: false,
      editable: !disabled,
      extensions: [
        StarterKit,
        Placeholder.configure({
          placeholder: "开始写作，或唤起 AI副驾驶继续写这一章...",
        }),
      ],
      content: value ? plainTextToEditorHtml(value) : "",
      onUpdate: ({ editor: ed }) => {
        if (streamingRef.current) return;
        const nextValue = ed.getText();
        syncedValueRef.current = { chapterId: chapterIdRef.current, value: nextValue };
        onChangeRef.current(nextValue);
      },
      onSelectionUpdate: ({ editor: ed }) => {
        const { from, to } = ed.state.selection;
        setSelectedText(from === to ? "" : ed.state.doc.textBetween(from, to, "\n"));
      },
      onFocus: () => onFocusChange?.(true),
      onBlur: () => onFocusChange?.(false),
    },
    [chapter.id]
  );

  useEffect(() => {
    if (!editor) return;
    editor.setEditable(!disabled);
  }, [disabled, editor]);

  useEffect(() => {
    if (!editor) return;
    const synced = syncedValueRef.current;
    if (synced.chapterId === chapter.id && synced.value === value) return;
    syncedValueRef.current = { chapterId: chapter.id, value };
    editor.commands.setContent(value ? plainTextToEditorHtml(value) : "", false);
  }, [chapter.id, editor, value]);

  useEffect(() => {
    if (!editor || !highlightQuery?.trim()) return;
    const needle = highlightQuery.trim().slice(0, 80);
    let matched = false;
    editor.state.doc.descendants((node, pos) => {
      if (matched || !node.isText || !node.text) return;
      const idx = node.text.indexOf(needle);
      if (idx < 0) {
        const short = needle.slice(0, 24);
        if (short.length >= 4 && node.text.includes(short)) {
          const i = node.text.indexOf(short);
          editor.chain().setTextSelection({ from: pos + i, to: pos + i + short.length }).scrollIntoView().run();
          matched = true;
          return false;
        }
        return;
      }
      editor.chain().setTextSelection({ from: pos + idx, to: pos + idx + needle.length }).scrollIntoView().run();
      matched = true;
      return false;
    });
    onHighlightConsumed?.();
  }, [editor, highlightQuery, onHighlightConsumed]);

  const outline = useMemo(() => chapter.outline_snapshot || {}, [chapter.outline_snapshot]);
  const defaultTitle = `第${chapter.order_index}章`;

  useEffect(() => {
    if (!titleFocusedRef.current) {
      setTitleDraft(chapter.title || "");
    }
  }, [chapter.id, chapter.title]);

  const commitTitle = () => {
    titleFocusedRef.current = false;
    const trimmed = titleDraft.trim();
    const next = trimmed || defaultTitle;
    const current = (chapter.title || "").trim();
    const effectiveCurrent = current || defaultTitle;
    if (!onTitleChange || next === effectiveCurrent) {
      setTitleDraft(chapter.title || "");
      return;
    }
    void onTitleChange(next);
  };

  const titleInputProps = {
    className: zenMode ? "writing-title-input writing-title-input--zen" : "writing-title-input",
    value: titleDraft,
    placeholder: defaultTitle,
    "aria-label": "章节标题",
    disabled: disabled || !onTitleChange,
    onChange: (e: ChangeEvent<HTMLInputElement>) => setTitleDraft(e.target.value),
    onFocus: () => {
      titleFocusedRef.current = true;
    },
    onBlur: commitTitle,
    onKeyDown: (e: KeyboardEvent<HTMLInputElement>) => {
      if (e.key === "Enter") {
        e.preventDefault();
        e.currentTarget.blur();
      } else if (e.key === "Escape") {
        setTitleDraft(chapter.title || "");
        e.currentTarget.blur();
      }
    },
  };

  return (
    <section
      className={`writing-canvas${zenMode ? " writing-canvas--zen" : ""}`}
      aria-label="章节正文"
    >
      {!zenMode ? (
        <header className="writing-canvas-header">
          <div>
            <p className="writing-kicker">写作台</p>
            <input {...titleInputProps} title="点击修改章节标题，Enter 保存，Esc 取消" />
          </div>
          <div className="writing-context-summary">
            {Array.isArray(outline.core_events) && outline.core_events.length ? (
              <span>{outline.core_events.slice(0, 2).join(" / ")}</span>
            ) : (
              <span>本章还没有推进卡，可先到大纲整理章节目标。</span>
            )}
          </div>
        </header>
      ) : (
        <input {...titleInputProps} title="点击修改章节标题，Enter 保存，Esc 取消" />
      )}

      <FloatingToolbar
        visible={Boolean(selectedText.trim())}
        selectedTextLength={selectedText.trim().length}
        disabled={disabled}
        onRewriteSelection={() => onRewriteSelection(selectedText)}
        onExpandSelection={() => onExpandSelection(selectedText)}
        onPolish={(level) => onPolishSelection(level, selectedText)}
        onDiagnose={onOpenDiagnosis}
      />

      <div className={`prose-editor writing-editor${streaming ? " prose-editor--streaming" : ""}`}>
        {editor ? <EditorContent editor={editor} /> : <p className="writing-editor-placeholder">正在加载编辑器…</p>}
      </div>
    </section>
  );
}
