"use client";

import { BusyButton } from "@/components/ActionStatus";
import type { CopilotPhase } from "@/lib/useCopilotStream";

type Props = {
  phase: CopilotPhase;
  instruction: string;
  onInstructionChange: (value: string) => void;
  onContinue: () => void;
  onStop?: () => void;
  onSave?: () => void;
  saving?: boolean;
  healthHint?: string | null;
  onOpenPaletteHint?: () => void;
};

const PHASE_LABEL: Record<CopilotPhase, string> = {
  idle: "就绪 — 继续写或 Ctrl+G",
  streaming: "AI 正在续写本章…",
  postCheck: "已完成 — 可查看章节健康度",
};

export function CopilotBar({
  phase,
  instruction,
  onInstructionChange,
  onContinue,
  onStop,
  onSave,
  saving,
  healthHint,
  onOpenPaletteHint,
}: Props) {
  const generating = phase === "streaming";

  return (
    <div className="copilot-bar" role="region" aria-label="AI 创作助手">
      <div className="copilot-bar__status">
        <span className={`copilot-bar__phase${generating ? " copilot-bar__phase--active" : ""}`}>
          {PHASE_LABEL[phase]}
        </span>
        {healthHint ? <span className="copilot-bar__hint">{healthHint}</span> : null}
      </div>
      <div className="copilot-bar__composer">
        <input
          className="copilot-bar__input"
          value={instruction}
          onChange={(e) => onInstructionChange(e.target.value)}
          placeholder="可选：描述下一步写作意图"
          disabled={generating}
          aria-label="写作指令"
        />
        <div className="copilot-bar__actions">
          <BusyButton
            type="button"
            className="btn btn-primary"
            disabled={saving}
            busy={generating}
            busyLabel="写作中…"
            onClick={onContinue}
          >
            继续写
          </BusyButton>
          {generating && onStop ? (
            <button type="button" className="btn btn-ghost" onClick={onStop}>
              中止
            </button>
          ) : null}
          {onSave ? (
            <button type="button" className="btn btn-ghost" disabled={generating || saving} onClick={onSave}>
              {saving ? "保存中..." : "保存"}
            </button>
          ) : null}
          {onOpenPaletteHint ? (
            <button
              type="button"
              className="btn btn-ghost btn-sm copilot-bar__cmd"
              onClick={onOpenPaletteHint}
              title="打开命令面板 (Ctrl+K)"
            >
              Ctrl K
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
