"""根据章节正文同步本章大纲，并锁定人物名册姓名."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter, Character
from app.services.book_export import html_to_plain
from app.services.character_roster import (
    ensure_story_cast,
    format_character_roster,
    get_protagonist_name,
    sanitize_outline_events,
)
from app.services.novel_rule_engine import enrich_outline_with_chapter_card, get_novel_config
from app.services.router_factory import get_model_router
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.constants import TaskType


def _parse_json(text: str) -> dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```\w*\n?", "", raw)
        raw = re.sub(r"\n?```\s*$", "", raw)
    return json.loads(raw)


async def sync_chapter_outline_from_content(
    db: AsyncSession,
    chapter_id: uuid.UUID,
    *,
    router: ModelRouter | None = None,
) -> dict[str, Any]:
    result = await db.execute(select(Chapter).where(Chapter.id == chapter_id))
    chapter = result.scalar_one_or_none()
    if not chapter:
        raise ValueError("Chapter not found")

    content = html_to_plain(chapter.content or "")
    if not content.strip():
        raise ValueError("章节正文为空，无法根据内容生成大纲")

    book_r = await db.execute(select(Book).where(Book.id == chapter.book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    await ensure_story_cast(db, chapter.book_id)
    char_r = await db.execute(select(Character).where(Character.book_id == chapter.book_id))
    characters = list(char_r.scalars().all())
    roster = format_character_roster(characters, book)
    protagonist = get_protagonist_name(book, characters)
    names = [c.name for c in characters if c.name]

    model_router = router or get_model_router()
    prompt = render_template(
        PromptTemplate.CHAPTER_OUTLINE_FROM_CONTENT,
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
                "content": "你是网文策划编辑。只输出合法 JSON。core_events 中人物名必须严格来自用户给出的名册。",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.25,
        response_format={"type": "json_object"},
    )
    data = _parse_json(resp.content)

    core_events = sanitize_outline_events(
        list(data.get("core_events") or []),
        names,
        protagonist,
    )
    emotion_curve = [str(x) for x in (data.get("emotion_curve") or []) if str(x).strip()]
    shuangdian = str(data.get("shuangdian_type") or "").strip()

    previous = dict(chapter.outline_snapshot or {})
    locked = {str(k) for k in (previous.get("locked_fields") or [])}
    snapshot = dict(previous)
    if core_events and "core_events" not in locked:
        snapshot["core_events"] = core_events
    if emotion_curve and "emotion_curve" not in locked:
        snapshot["emotion_curve"] = emotion_curve
    if shuangdian and "shuangdian_type" not in locked:
        snapshot["shuangdian_type"] = shuangdian
    snapshot = enrich_outline_with_chapter_card(
        book,
        chapter,
        snapshot,
        config=get_novel_config(book),
    )
    chapter.outline_snapshot = snapshot
    await db.flush()
    return snapshot
