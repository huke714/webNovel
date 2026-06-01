"""将 TXT / Markdown / DOCX 章节文件导入书籍。"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.outline_manage import (
    _delete_book_nse_state,
    add_manual_chapter,
    delete_chapters_batch_and_renumber,
    prune_empty_volumes,
)

if TYPE_CHECKING:
    from app.models import Chapter

CHAPTER_HEADING_RE = re.compile(
    r"^第\s*([0-9一二三四五六七八九十百千万零〇两]+)\s*章(?:\s+(.+))?$"
)
SEPARATOR_RE = re.compile(r"^[-=]{3,}\s*$")
MD_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
BOOK_HEADER_RE = re.compile(r"^[=]{3,}\s*$|^\[?目录大纲\]?$")


@dataclass
class ParsedChapter:
    title: str
    content: str


def detect_import_format(filename: str, content_type: str | None = None) -> str:
    name = (filename or "").lower()
    if name.endswith(".md") or name.endswith(".markdown"):
        return "md"
    if name.endswith(".docx"):
        return "docx"
    if name.endswith(".txt"):
        return "txt"
    ctype = (content_type or "").lower()
    if "wordprocessingml" in ctype:
        return "docx"
    if "markdown" in ctype:
        return "md"
    return "txt"


def _normalize_title_line(line: str) -> str:
    stripped = line.strip()
    md = MD_HEADING_RE.match(stripped)
    if md:
        return md.group(2).strip()
    return stripped


def _chapter_title_from_heading(line: str) -> tuple[str, str] | None:
    """返回 (展示标题, 章节名)。"""
    clean = _normalize_title_line(line)
    match = CHAPTER_HEADING_RE.match(clean)
    if not match:
        return None
    suffix = (match.group(2) or "").strip()
    display = clean
    title = suffix or clean
    return display, title


def _is_chapter_boundary(line: str) -> tuple[str, str] | None:
    parsed = _chapter_title_from_heading(line)
    if parsed:
        return parsed
    md = MD_HEADING_RE.match(line.strip())
    if not md:
        return None
    inner = md.group(2).strip()
    if CHAPTER_HEADING_RE.match(inner):
        return _chapter_title_from_heading(inner)
    if md.group(1) == "##":
        return inner, inner
    return None


def _strip_book_header(text: str) -> str:
    lines = text.split("\n")
    if len(lines) <= 1:
        return text.strip()
    start = 0
    if lines and lines[0].strip() and not _is_chapter_boundary(lines[0]):
        start = 1
        if start < len(lines) and BOOK_HEADER_RE.match(lines[start].strip()):
            start += 1
        while start < len(lines) and not lines[start].strip():
            start += 1
        if start < len(lines) and lines[start].strip().startswith(">"):
            start += 1
            while start < len(lines) and not lines[start].strip():
                start += 1
        if start < len(lines) and lines[start].strip().startswith("梗概"):
            start += 1
            while start < len(lines) and not lines[start].strip():
                start += 1
    return "\n".join(lines[start:]).strip()


def parse_text_chapters(text: str) -> list[ParsedChapter]:
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []

    lines = normalized.split("\n")
    boundaries: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        parsed = _is_chapter_boundary(line)
        if parsed:
            boundaries.append((index, parsed[1]))

    if not boundaries:
        body = _strip_book_header(normalized)
        if body:
            return [ParsedChapter(title="导入章节", content=body)]
        return []

    chapters: list[ParsedChapter] = []
    for idx, (start_line, title) in enumerate(boundaries):
        end_line = boundaries[idx + 1][0] if idx + 1 < len(boundaries) else len(lines)
        body_start = start_line + 1
        if body_start < end_line and SEPARATOR_RE.match(lines[body_start].strip()):
            body_start += 1
        while body_start < end_line and not lines[body_start].strip():
            body_start += 1
        body = "\n".join(lines[body_start:end_line]).strip()
        if body:
            chapters.append(ParsedChapter(title=title or f"第{idx + 1}章", content=body))
    return chapters


def parse_markdown_chapters(text: str) -> list[ParsedChapter]:
    return parse_text_chapters(text)


def parse_docx_chapters(data: bytes) -> list[ParsedChapter]:
    from docx import Document

    doc = Document(io.BytesIO(data))
    chapters: list[ParsedChapter] = []
    current_title: str | None = None
    current_parts: list[str] = []

    def flush() -> None:
        nonlocal current_title, current_parts
        if current_title and current_parts:
            body = "\n\n".join(part for part in current_parts if part).strip()
            if body:
                chapters.append(ParsedChapter(title=current_title, content=body))
        current_title = None
        current_parts = []

    for para in doc.paragraphs:
        text = (para.text or "").strip()
        if not text:
            if current_parts:
                current_parts.append("")
            continue

        style_name = (para.style.name or "").lower() if para.style else ""
        is_heading = style_name.startswith("heading")
        chapter_heading = _chapter_title_from_heading(text)

        if is_heading or chapter_heading:
            flush()
            if chapter_heading:
                current_title = chapter_heading[1]
            else:
                current_title = text
            continue

        if current_title is None:
            if chapter_heading:
                current_title = chapter_heading[1]
            continue
        current_parts.append(text)

    flush()

    if chapters:
        return chapters

    fallback = "\n\n".join((para.text or "").strip() for para in doc.paragraphs if (para.text or "").strip())
    if fallback:
        return [ParsedChapter(title="导入章节", content=fallback)]
    return []


def parse_import_bytes(data: bytes, fmt: str) -> list[ParsedChapter]:
    fmt = (fmt or "txt").lower()
    if fmt == "docx":
        return parse_docx_chapters(data)
    text = data.decode("utf-8-sig")
    if fmt == "md":
        return parse_markdown_chapters(text)
    return parse_text_chapters(text)


async def clear_book_chapters_for_import(db: AsyncSession, book_id) -> int:
    from app.models import Chapter

    result = await db.execute(select(Chapter.id).where(Chapter.book_id == book_id))
    ids = [row[0] for row in result.all()]
    if not ids:
        return 0
    deleted, _ = await delete_chapters_batch_and_renumber(db, book_id, ids)
    await _delete_book_nse_state(db, book_id)
    await prune_empty_volumes(db, book_id)
    return deleted


async def import_chapters_into_book(
    db: AsyncSession,
    book_id,
    chapters: list[ParsedChapter],
    *,
    mode: str = "append",
) -> tuple[int, list[Chapter]]:
    from app.models import Chapter

    cleaned = [ch for ch in chapters if (ch.content or "").strip()]
    if not cleaned:
        raise ValueError("未识别到可导入的章节正文")

    if mode == "replace":
        await clear_book_chapters_for_import(db, book_id)

    created: list[Chapter] = []
    for item in cleaned:
        chapter = await add_manual_chapter(
            db,
            book_id,
            title=(item.title or "导入章节").strip() or "导入章节",
        )
        chapter.content = item.content.strip()
        created.append(chapter)

    await db.flush()
    for chapter in created:
        await db.refresh(chapter)
    return len(created), created
