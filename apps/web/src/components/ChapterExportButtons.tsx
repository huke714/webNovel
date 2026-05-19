"use client";

import { BusyButton } from "@/components/ActionStatus";

export type ExportFormat = "txt" | "md" | "docx";

type Props = {
  hasContent: boolean;
  disabled?: boolean;
  exportBusy: ExportFormat | null;
  onExport: (format: ExportFormat) => void;
  compact?: boolean;
};

/** 单章导出：TXT / Markdown / Word */
export function ChapterExportButtons({
  hasContent,
  disabled,
  exportBusy,
  onExport,
  compact = false,
}: Props) {
  const blocked = disabled || !hasContent;

  return (
    <div className="chapter-export" style={compact ? undefined : { marginTop: "0.5rem" }}>
      {!compact && <span className="chapter-export-label">导出本章</span>}
      <div className="chapter-export-actions">
        <BusyButton
          type="button"
          className="btn btn-ghost"
          style={{ fontSize: compact ? "0.8rem" : undefined }}
          disabled={blocked}
          busy={exportBusy === "txt"}
          busyLabel="导出中…"
          onClick={() => onExport("txt")}
        >
          TXT
        </BusyButton>
        <BusyButton
          type="button"
          className="btn btn-ghost"
          style={{ fontSize: compact ? "0.8rem" : undefined }}
          disabled={blocked}
          busy={exportBusy === "md"}
          busyLabel="导出中…"
          onClick={() => onExport("md")}
        >
          MD
        </BusyButton>
        <BusyButton
          type="button"
          className="btn btn-ghost"
          style={{ fontSize: compact ? "0.8rem" : undefined }}
          disabled={blocked}
          busy={exportBusy === "docx"}
          busyLabel="导出中…"
          onClick={() => onExport("docx")}
        >
          Word
        </BusyButton>
      </div>
    </div>
  );
}
