"use client";

import type { Chapter } from "@webnovel/shared";
import { BusyButton } from "@/components/ActionStatus";

type OutlineSnap = {
  core_events?: string[];
  shuangdian_type?: string;
  emotion_curve?: string[];
  conflict?: string;
  gain?: string;
  hook?: string;
};

type Props = {
  chapter: Chapter;
  outline: OutlineSnap;
  onSyncOutline: () => void;
  syncBusy: boolean;
  syncDisabled: boolean;
  variant?: "inline" | "full";
};

function hasOutlineContent(outline: OutlineSnap): boolean {
  return Boolean(
    outline.shuangdian_type ||
      outline.conflict ||
      outline.gain ||
      outline.hook ||
      (outline.emotion_curve || []).length ||
      (outline.core_events || []).length
  );
}

export function ChapterOutlineRefPanel({
  chapter,
  outline,
  onSyncOutline,
  syncBusy,
  syncDisabled,
  variant = "full",
}: Props) {
  const filled = hasOutlineContent(outline);

  if (variant === "inline") {
    return (
      <div className="chapter-progress-card">
        <header className="chapter-progress-card-head">
          <div>
            <h3 className="chapter-progress-card-title">本章推进卡</h3>
            <p className="chapter-progress-card-sub">
              第 {chapter.order_index} 章 · {chapter.title || "未命名"}
            </p>
          </div>
          <BusyButton
            type="button"
            className="btn btn-ghost btn-sm"
            disabled={syncDisabled}
            busy={syncBusy}
            busyLabel="同步中…"
            onClick={onSyncOutline}
            title="根据正文同步大纲"
          >
            同步大纲
          </BusyButton>
        </header>

        {!filled ? (
          <p className="chapter-progress-card-empty">
            尚未填写推进卡，可在大纲页编辑；有正文后可「同步大纲」。
          </p>
        ) : (
          <>
            <dl className="chapter-progress-grid">
              <div className="chapter-progress-cell">
                <dt>爽点</dt>
                <dd>{outline.shuangdian_type || "—"}</dd>
              </div>
              <div className="chapter-progress-cell">
                <dt>冲突</dt>
                <dd>{outline.conflict || "—"}</dd>
              </div>
              <div className="chapter-progress-cell">
                <dt>收益</dt>
                <dd>{outline.gain || "—"}</dd>
              </div>
              <div className="chapter-progress-cell">
                <dt>钩子</dt>
                <dd>{outline.hook || "—"}</dd>
              </div>
            </dl>
            {(outline.emotion_curve || []).length > 0 ? (
              <p className="chapter-progress-emotion">
                <span className="chapter-progress-emotion-label">情绪</span>
                {(outline.emotion_curve || []).join(" → ")}
              </p>
            ) : null}
            {(outline.core_events || []).length > 0 ? (
              <details className="chapter-progress-events" open>
                <summary>核心情节点（{(outline.core_events || []).length}）</summary>
                <ul>
                  {(outline.core_events || []).map((e, i) => (
                    <li key={i}>{e}</li>
                  ))}
                </ul>
              </details>
            ) : null}
          </>
        )}
      </div>
    );
  }

  return (
    <div className="chapter-ref-panel">
      <p className="chapter-ref-panel-hint">
        第 {chapter.order_index} 章 · {chapter.title || "未命名"}。正文生成会优先参考下列推进卡。
      </p>
      <dl className="chapter-ref-dl chapter-ref-dl--wide">
        <div className="chapter-ref-row">
          <dt>爽点</dt>
          <dd>{outline.shuangdian_type || "—"}</dd>
        </div>
        <div className="chapter-ref-row">
          <dt>冲突</dt>
          <dd>{outline.conflict || "—"}</dd>
        </div>
        <div className="chapter-ref-row">
          <dt>收益</dt>
          <dd>{outline.gain || "—"}</dd>
        </div>
        <div className="chapter-ref-row">
          <dt>钩子</dt>
          <dd>{outline.hook || "—"}</dd>
        </div>
        <div className="chapter-ref-row">
          <dt>情绪</dt>
          <dd>{(outline.emotion_curve || []).join(" → ") || "—"}</dd>
        </div>
      </dl>
      {(outline.core_events || []).length > 0 ? (
        <div className="chapter-ref-events-block">
          <h4 className="chapter-ref-events-title">核心情节点</h4>
          <ul className="chapter-ref-events chapter-ref-events--wide">
            {(outline.core_events || []).map((e, i) => (
              <li key={i}>{e}</li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="chapter-ref-panel-empty">尚未填写情节点，可在大纲页编辑或生成后同步。</p>
      )}
      <BusyButton
        type="button"
        className="btn btn-ghost"
        style={{ marginTop: "0.75rem" }}
        disabled={syncDisabled}
        busy={syncBusy}
        busyLabel="同步中…"
        onClick={onSyncOutline}
      >
        根据正文同步大纲
      </BusyButton>
      <p className="chapter-ref-panel-foot">以人物表姓名为准，避免大纲人名错乱</p>
    </div>
  );
}
