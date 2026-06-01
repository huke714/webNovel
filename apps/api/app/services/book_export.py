"""将书籍章节导出为 TXT / Markdown / DOCX."""

from __future__ import annotations

import io
import re
from html import unescape
from typing import TYPE_CHECKING
from urllib.parse import quote

if TYPE_CHECKING:
    from app.models import Book, Chapter, Volume


def html_to_plain(text: str) -> str:
    s = (text or "").strip()
    if not s:
        return ""
    if "<" not in s and ">" not in s:
        return s
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</p>\s*", "\n\n", s)
    s = re.sub(r"(?i)</div>\s*", "\n", s)
    s = re.sub(r"(?i)<[^>]+>", "", s)
    s = unescape(s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def safe_export_basename(title: str) -> str:
    raw = (title or "book").strip() or "book"
    safe = "".join(c if c.isalnum() or c in "._-" or "\u4e00" <= c <= "\u9fff" else "_" for c in raw)
    return safe[:80] or "book"


def chapter_plain(ch: Chapter) -> str:
    return html_to_plain(ch.content or "")


def chapter_display_title(ch: Chapter) -> str:
    prefix = f"第{ch.order_index}章"
    title = (ch.title or "").strip()
    if not title:
        return prefix
    if re.match(r"^第\s*[0-9一二三四五六七八九十百千万零〇两]+\s*章", title):
        return title
    return f"{prefix} {title}"


def build_txt(book: Book, chapters: list[Chapter]) -> bytes:
    lines = [book.title, "=" * min(len(book.title), 40), ""]
    if book.logline:
        lines.extend([book.logline, ""])
    for ch in chapters:
        body = chapter_plain(ch)
        if not body:
            continue
        title = chapter_display_title(ch)
        lines.extend([title, "-" * min(len(title), 40), body, ""])
    return "\n".join(lines).encode("utf-8")


def build_md(book: Book, chapters: list[Chapter]) -> bytes:
    lines = [f"# {book.title}", ""]
    if book.logline:
        lines.extend([f"> {book.logline}", ""])
    for ch in chapters:
        body = chapter_plain(ch)
        if not body:
            continue
        title = chapter_display_title(ch)
        lines.extend([f"## {title}", "", body, ""])
    return "\n".join(lines).encode("utf-8")


def build_docx(book: Book, chapters: list[Chapter]) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(book.title, 0)
    if book.logline:
        doc.add_paragraph(book.logline)
    for ch in chapters:
        body = chapter_plain(ch)
        if not body:
            continue
        title = chapter_display_title(ch)
        doc.add_heading(title, level=1)
        for para in body.split("\n\n"):
            p = para.strip()
            if p:
                doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def chapter_export_basename(book: Book, chapter: Chapter) -> str:
    ch_title = chapter_display_title(chapter)
    book_part = safe_export_basename(book.title)
    ch_part = safe_export_basename(ch_title)
    return f"{book_part}_{ch_part}"[:120] or "chapter"


def build_book_export(
    book: Book,
    chapters: list[Chapter],
    fmt: str,
) -> tuple[bytes, str, str]:
    """返回 (内容字节, 文件名, MIME)."""
    fmt = (fmt or "txt").lower()
    base = safe_export_basename(book.title)
    with_body = [c for c in chapters if chapter_plain(c)]
    if not with_body:
        raise ValueError("没有可导出的章节正文")

    if fmt == "md":
        return build_md(book, with_body), f"{base}.md", "text/markdown; charset=utf-8"
    if fmt == "docx":
        return build_docx(book, with_body), f"{base}.docx", (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    return build_txt(book, with_body), f"{base}.txt", "text/plain; charset=utf-8"


def build_chapter_export(
    book: Book,
    chapter: Chapter,
    fmt: str,
) -> tuple[bytes, str, str]:
    """导出单章正文。"""
    if not chapter_plain(chapter):
        raise ValueError("本章正文为空，无法导出")
    fmt = (fmt or "txt").lower()
    base = chapter_export_basename(book, chapter)
    chapters = [chapter]
    if fmt == "md":
        return build_md(book, chapters), f"{base}.md", "text/markdown; charset=utf-8"
    if fmt == "docx":
        return build_docx(book, chapters), f"{base}.docx", (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    return build_txt(book, chapters), f"{base}.txt", "text/plain; charset=utf-8"


def _chapter_outline_meta(ch: Chapter) -> dict:
    snap = ch.outline_snapshot or {}
    return {
        "title": (ch.title or "").strip() or f"第{ch.order_index}章",
        "order_index": ch.order_index,
        "core_events": [str(e).strip() for e in (snap.get("core_events") or []) if str(e).strip()],
        "shuangdian_type": str(snap.get("shuangdian_type") or "").strip(),
        "emotion_curve": [str(x).strip() for x in (snap.get("emotion_curve") or []) if str(x).strip()],
        "has_body": bool(chapter_plain(ch)),
        "summary": (ch.summary or "").strip(),
    }


def _iter_volume_sections(
    volumes: list[Volume],
    chapters: list[Chapter],
) -> list[tuple[str, list[Chapter]]]:
    if not chapters:
        return []
    vol_by_id = {v.id: v for v in volumes}
    sections: list[tuple[str, list[Chapter]]] = []
    _unset = object()
    current_key: uuid.UUID | None | object = _unset
    current_chs: list[Chapter] = []

    def flush() -> None:
        nonlocal current_chs, current_key
        if not current_chs:
            return
        if current_key is None or current_key is _unset:
            label = "未分卷"
        else:
            vol = vol_by_id.get(current_key)  # type: ignore[arg-type]
            label = (vol.title if vol else "分卷").strip() or "分卷"
        sections.append((label, current_chs))
        current_chs = []

    for ch in sorted(chapters, key=lambda c: c.order_index):
        vid = ch.volume_id
        if vid != current_key:
            flush()
            current_key = vid
        current_chs.append(ch)
    flush()
    return sections


def _append_chapter_outline_txt(lines: list[str], ch: Chapter) -> None:
    meta = _chapter_outline_meta(ch)
    status = "已写正文" if meta["has_body"] else "仅大纲"
    lines.append(f"  第{meta['order_index']}章 {meta['title']}（{status}）")
    if meta["shuangdian_type"]:
        lines.append(f"    爽点：{meta['shuangdian_type']}")
    if meta["emotion_curve"]:
        lines.append(f"    情绪：{' → '.join(meta['emotion_curve'])}")
    if meta["core_events"]:
        lines.append("    核心事件：")
        for ev in meta["core_events"]:
            lines.append(f"      · {ev}")
    elif meta["summary"]:
        lines.append(f"    摘要：{meta['summary'][:300]}")
    lines.append("")


def build_outline_txt(book: Book, volumes: list[Volume], chapters: list[Chapter]) -> bytes:
    lines = [book.title, "【目录大纲】", ""]
    if book.logline:
        lines.extend([f"梗概：{book.logline}", ""])
    for vol_title, vol_chapters in _iter_volume_sections(volumes, chapters):
        lines.append(f"■ {vol_title}")
        for ch in vol_chapters:
            _append_chapter_outline_txt(lines, ch)
        lines.append("")
    text = "\n".join(lines).rstrip() + "\n"
    return text.encode("utf-8")


def _append_chapter_outline_md(lines: list[str], ch: Chapter) -> None:
    meta = _chapter_outline_meta(ch)
    status = "已写正文" if meta["has_body"] else "仅大纲"
    lines.append(f"### 第{meta['order_index']}章 {meta['title']}（{status}）")
    lines.append("")
    if meta["shuangdian_type"]:
        lines.append(f"- **爽点**：{meta['shuangdian_type']}")
    if meta["emotion_curve"]:
        lines.append(f"- **情绪**：{' → '.join(meta['emotion_curve'])}")
    if meta["core_events"]:
        lines.append("- **核心事件**：")
        for ev in meta["core_events"]:
            lines.append(f"  - {ev}")
    elif meta["summary"]:
        lines.append(f"- **摘要**：{meta['summary'][:300]}")
    lines.append("")


def build_outline_md(book: Book, volumes: list[Volume], chapters: list[Chapter]) -> bytes:
    lines = [f"# {book.title}", "", "## 目录大纲", ""]
    if book.logline:
        lines.extend([f"> {book.logline}", ""])
    for vol_title, vol_chapters in _iter_volume_sections(volumes, chapters):
        lines.append(f"## {vol_title}")
        lines.append("")
        for ch in vol_chapters:
            _append_chapter_outline_md(lines, ch)
    return ("\n".join(lines).rstrip() + "\n").encode("utf-8")


def build_outline_docx(book: Book, volumes: list[Volume], chapters: list[Chapter]) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(book.title, 0)
    doc.add_heading("目录大纲", level=1)
    if book.logline:
        doc.add_paragraph(book.logline)
    for vol_title, vol_chapters in _iter_volume_sections(volumes, chapters):
        doc.add_heading(vol_title, level=2)
        for ch in vol_chapters:
            meta = _chapter_outline_meta(ch)
            status = "已写正文" if meta["has_body"] else "仅大纲"
            doc.add_heading(f"第{meta['order_index']}章 {meta['title']}（{status}）", level=3)
            if meta["shuangdian_type"]:
                doc.add_paragraph(f"爽点：{meta['shuangdian_type']}")
            if meta["emotion_curve"]:
                doc.add_paragraph(f"情绪：{' → '.join(meta['emotion_curve'])}")
            if meta["core_events"]:
                doc.add_paragraph("核心事件：")
                for ev in meta["core_events"]:
                    doc.add_paragraph(ev, style="List Bullet")
            elif meta["summary"]:
                doc.add_paragraph(f"摘要：{meta['summary'][:500]}")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_outline_export(
    book: Book,
    volumes: list[Volume],
    chapters: list[Chapter],
    fmt: str,
) -> tuple[bytes, str, str]:
    if not chapters:
        raise ValueError("暂无章节大纲，请先生成全书大纲")
    fmt = (fmt or "txt").lower()
    base = safe_export_basename(book.title)
    filename_base = f"{base}_目录大纲"
    if fmt == "md":
        return build_outline_md(book, volumes, chapters), f"{filename_base}.md", "text/markdown; charset=utf-8"
    if fmt == "docx":
        return (
            build_outline_docx(book, volumes, chapters),
            f"{filename_base}.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    return build_outline_txt(book, volumes, chapters), f"{filename_base}.txt", "text/plain; charset=utf-8"


def content_disposition_attachment(filename: str) -> str:
    ascii_name = filename.encode("ascii", "ignore").decode() or "export"
    encoded = quote(filename)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"
