"use client";

import { useState } from "react";

export type PolishLevel = "light" | "medium" | "deep";

type Props = {
  visible: boolean;
  selectedTextLength: number;
  disabled?: boolean;
  onRewriteSelection: () => void;
  onExpandSelection: () => void;
  onPolish: (level: PolishLevel) => void;
  onDiagnose: () => void;
};

const POLISH_LABELS: Record<PolishLevel, string> = {
  light: "轻度润色",
  medium: "中度润色",
  deep: "深度润色",
};

/** Contextual AI actions for selected prose; primary generation lives in CopilotBar. */
export function FloatingToolbar({
  visible,
  selectedTextLength,
  disabled,
  onRewriteSelection,
  onExpandSelection,
  onPolish,
  onDiagnose,
}: Props) {
  const [polishOpen, setPolishOpen] = useState(false);

  return (
    <div
      className={`floating-toolbar${visible ? " floating-toolbar--visible" : ""}`}
      role="toolbar"
      aria-label="AI写作工具栏"
      aria-hidden={!visible}
    >
      <div className="floating-toolbar__primary">
        <span className="floating-toolbar__meta">已选 {selectedTextLength} 字</span>
        <button
          type="button"
          className="btn btn-primary"
          disabled={disabled}
          onMouseDown={(e) => e.preventDefault()}
          onClick={onRewriteSelection}
        >
          改写
        </button>
        <button
          type="button"
          className="btn btn-ghost"
          disabled={disabled}
          onMouseDown={(e) => e.preventDefault()}
          onClick={onExpandSelection}
        >
          扩写
        </button>
        <div className="floating-toolbar__polish">
          <button
            type="button"
            className="btn btn-ghost"
            disabled={disabled}
            aria-expanded={polishOpen}
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => setPolishOpen((v) => !v)}
          >
            润色 ▾
          </button>
          {polishOpen ? (
            <div className="floating-toolbar__polish-menu" role="menu">
              {(Object.keys(POLISH_LABELS) as PolishLevel[]).map((level) => (
                <button
                  key={level}
                  type="button"
                  role="menuitem"
                  className="btn btn-ghost btn-sm"
                  disabled={disabled}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    setPolishOpen(false);
                    onPolish(level);
                  }}
                >
                  {POLISH_LABELS[level]}
                </button>
              ))}
            </div>
          ) : null}
        </div>
        <button
          type="button"
          className="btn btn-ghost"
          disabled={disabled}
          onMouseDown={(e) => e.preventDefault()}
          onClick={onDiagnose}
        >
          诊断
        </button>
      </div>
    </div>
  );
}
