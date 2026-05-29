"use client";

import { useEffect } from "react";

const SHORTCUTS = [
  { keys: "Ctrl+K", label: "打开命令面板" },
  { keys: "Ctrl+N", label: "新增章节" },
  { keys: "Ctrl+S", label: "保存当前章节" },
  { keys: "Ctrl+G", label: "AI 继续写" },
  { keys: "Ctrl+D", label: "AI 小说诊断" },
  { keys: "Ctrl+P", label: "切换禅模式" },
  { keys: "Ctrl+/", label: "快捷键帮助" },
  { keys: "Esc", label: "关闭面板 / 命令面板" },
];

type Props = {
  open: boolean;
  onClose: () => void;
};

export function ShortcutsHelpModal({ open, onClose }: Props) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="command-palette-overlay" role="presentation" onMouseDown={onClose}>
      <div
        className="command-palette shortcuts-help"
        role="dialog"
        aria-modal="true"
        aria-label="键盘快捷键"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <header className="shortcuts-help__header">
          <h2>键盘快捷键</h2>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
            关闭
          </button>
        </header>
        <ul className="shortcuts-help__list">
          {SHORTCUTS.map((row) => (
            <li key={row.keys}>
              <kbd>{row.keys}</kbd>
              <span>{row.label}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
