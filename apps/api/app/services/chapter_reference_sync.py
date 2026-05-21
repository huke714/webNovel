"""保存章节后同步摘要与大纲，写入记忆供后续生成引用（不运行诊断）."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter, Character
from app.services.book_export import html_to_plain
from app.services.character_roster import (
    ensure_story_cast,
    format_character_roster,
    get_protagonist_name,
)
from app.services.chapter_outline_sync import sync_chapter_outline_from_content
from app.services.generation_state import merge_generation_meta, now_iso
from app.services.router_factory import get_model_router
from app.vector_store import get_vector_store
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType


@dataclass
class ChapterReferenceSyncResult:
    summary_updated: bool
    outline_synced: bool
    summary: str = ""

    @property
    def message(self) -> str:
        parts: list[str] = []
        if self.summary_updated:
            parts.append("已生成本章摘要并写入记忆")
        if self.outline_synced:
            parts.append("已根据正文同步本章大纲")
        return "；".join(parts) if parts else "已保存"


def _parse_json(text: str) -> dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```\w*\n?", "", raw)
        raw = re.sub(r"\n?```\s*$", "", raw)
    return json.loads(raw)


async def generate_chapter_summary_from_content(
    db: AsyncSession,
    chapter: Chapter,
    book: Book,
    *,
    router: ModelRouter | None = None,
) -> str:
    content = html_to_plain(chapter.content or "")
    if not content.strip():
        raise ValueError("章节正文为空，无法生成摘要")

    await ensure_story_cast(db, chapter.book_id)
    char_r = await db.execute(select(Character).where(Character.book_id == chapter.book_id))
    characters = list(char_r.scalars().all())
    roster = format_character_roster(characters, book)
    protagonist = get_protagonist_name(book, characters)

    model_router = router or get_model_router()
    prompt = render_template(
        PromptTemplate.CHAPTER_SUMMARY_FROM_CONTENT,
        protagonist_name=protagonist,
        character_roster=roster,
        order_index=chapter.order_index,
        title=chapter.title or f"第{chapter.order_index}章",
        content=content[:12000],
    )
    resp = await model_router.complete(
        TaskType.OUTLINE_EXPAND,
        [
            {
                "role": "system",
                "content": "你是网文责编。只输出合法 JSON，摘要中人物名必须来自名册。",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.25,
        response_format={"type": "json_object"},
    )
    data = _parse_json(resp.content)
    summary = str(data.get("summary") or "").strip()
    if not summary:
        raise RuntimeError("AI 未返回有效章节摘要")
    return summary


async def persist_chapter_summary(
    db: AsyncSession,
    chapter: Chapter,
    summary: str,
) -> None:
    text = (summary or "").strip()
    chapter.summary = text
    if text:
        await get_vector_store().upsert_chapter_summary_async(
            str(chapter.id),
            str(chapter.book_id),
            text,
            str(chapter.volume_id) if chapter.volume_id else None,
        )
    await db.flush()


async def sync_chapter_reference_after_save(
    db: AsyncSession,
    chapter_id: uuid.UUID,
    *,
    router: ModelRouter | None = None,
    sync_outline: bool = True,
) -> ChapterReferenceSyncResult:
    """
    根据正文更新 chapter.summary（向量记忆）与可选的本章大纲快照。
    不触发章节诊断。
    """
    result = await db.execute(select(Chapter).where(Chapter.id == chapter_id))
    chapter = result.scalar_one_or_none()
    if not chapter:
        raise ValueError("Chapter not found")

    book_r = await db.execute(select(Book).where(Book.id == chapter.book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    model_router = router or get_model_router()
    summary_updated = False
    outline_synced = False
    summary_text = ""

    try:
        summary_text = await generate_chapter_summary_from_content(
            db, chapter, book, router=model_router
        )
        await persist_chapter_summary(db, chapter, summary_text)
        summary_updated = True
    except Exception:
        # 摘要失败不阻断大纲同步
        pass

    if sync_outline:
        try:
            await sync_chapter_outline_from_content(db, chapter_id, router=model_router)
            outline_synced = True
        except Exception:
            pass

    chapter.generation_meta = merge_generation_meta(
        chapter.generation_meta,
        reference_synced_at=now_iso(),
        reference_summary_synced=summary_updated,
        reference_outline_synced=outline_synced,
    )
    if summary_updated and (chapter.content or "").strip():
        if chapter.status == "draft":
            chapter.status = "generated"

    await db.flush()
    return ChapterReferenceSyncResult(
        summary_updated=summary_updated,
        outline_synced=outline_synced,
        summary=summary_text,
    )
