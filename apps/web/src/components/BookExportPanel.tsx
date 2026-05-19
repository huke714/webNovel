"use client";

import { BusyButton } from "@/components/ActionStatus";

type Format = "txt" | "md" | "docx";

type Props = {
  generatedCount: number;
  chapterCount: number;
  activeBtn: string | null;
  actionBusy: boolean;
  onExport: (format: Format) => void;
  onExportOutline?: (format: Format) => void;
  /** 大纲页用紧凑标题；设置页可省略 */
  showHeading?: boolean;
};

export function BookExportPanel({
  generatedCount,
  chapterCount,
  activeBtn,
  actionBusy,
  onExport,
  onExportOutline,
  showHeading = true,
}: Props) {
  const bodyDisabled = actionBusy || generatedCount === 0;
  const outlineDisabled = actionBusy || chapterCount === 0;

  return (
    <section
      style={{
        marginTop: "1.25rem",
        paddingTop: "1.25rem",
        borderTop: "1px solid var(--border)",
      }}
    >
      {showHeading && (
        <h3 style={{ fontSize: "0.95rem", marginBottom: "0.35rem" }}>导出</h3>
      )}

      <h4 style={{ fontSize: "0.85rem", marginBottom: "0.35rem", color: "var(--text)" }}>已写章节正文</h4>
      <p style={{ fontSize: "0.85rem", color: "var(--muted)", margin: "0 0 0.75rem" }}>
        已生成正文 {generatedCount} / {chapterCount} 章
        {generatedCount === 0 ? "，请先在「写作」中完成章节后再导出" : ""}
      </p>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "1.25rem" }}>
        <BusyButton
          type="button"
          className="btn btn-primary"
          busy={activeBtn === "export-txt"}
          busyLabel="导出中…"
          disabled={bodyDisabled}
          onClick={() => onExport("txt")}
        >
          正文 TXT
        </BusyButton>
        <BusyButton
          type="button"
          className="btn btn-ghost"
          busy={activeBtn === "export-md"}
          busyLabel="导出中…"
          disabled={bodyDisabled}
          onClick={() => onExport("md")}
        >
          正文 MD
        </BusyButton>
        <BusyButton
          type="button"
          className="btn btn-ghost"
          busy={activeBtn === "export-docx"}
          busyLabel="导出中…"
          disabled={bodyDisabled}
          onClick={() => onExport("docx")}
        >
          正文 Word
        </BusyButton>
      </div>

      {onExportOutline ? (
        <>
          <h4 style={{ fontSize: "0.85rem", marginBottom: "0.35rem", color: "var(--text)" }}>目录大纲</h4>
          <p style={{ fontSize: "0.85rem", color: "var(--muted)", margin: "0 0 0.75rem" }}>
            导出分卷分章目录（爽点、情绪、核心事件），共 {chapterCount} 章，不含正文
          </p>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <BusyButton
              type="button"
              className="btn btn-primary"
              busy={activeBtn === "export-outline-txt"}
              busyLabel="导出中…"
              disabled={outlineDisabled}
              onClick={() => onExportOutline("txt")}
            >
              目录 TXT
            </BusyButton>
            <BusyButton
              type="button"
              className="btn btn-ghost"
              busy={activeBtn === "export-outline-md"}
              busyLabel="导出中…"
              disabled={outlineDisabled}
              onClick={() => onExportOutline("md")}
            >
              目录 MD
            </BusyButton>
            <BusyButton
              type="button"
              className="btn btn-ghost"
              busy={activeBtn === "export-outline-docx"}
              busyLabel="导出中…"
              disabled={outlineDisabled}
              onClick={() => onExportOutline("docx")}
            >
              目录 Word
            </BusyButton>
          </div>
        </>
      ) : null}
    </section>
  );
}
