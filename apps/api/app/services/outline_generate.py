"""AI 大纲展开."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Book, Chapter, Character, Volume, WorldSetting
from app.services.narrative_logic import ensure_narrative_logic, format_narrative_logic_text
from webnovel_model_router import ModelRouter
from webnovel_shared.constants import TaskType

MIN_CHAPTER_COUNT = 5
MAX_CHAPTER_COUNT = 200


def _build_outline_prompt(
    book: Book,
    world: WorldSetting | None,
    char_names: list[str],
    chapter_count: int | None,
    narrative_logic_text: str,
) -> str:
    world_text = world.era_background if world else "（未设定）"
    chars_text = "、".join(char_names) if char_names else "（待补充）"

    if chapter_count is not None:
        count_rule = (
            f"【硬性要求】全书章节总数必须恰好为 {chapter_count} 章，分 2–5 卷，各卷章节数大致均衡。"
            f"JSON 中所有卷的 chapters 数组长度之和必须等于 {chapter_count}，不得多也不得少。"
        )
    else:
        count_rule = (
            "请根据梗概体量合理安排章节总数，建议 15–40 章；分 2–4 卷，各卷章节数大致均衡。"
        )

    return f"""将梗概展开为分卷分章大纲（JSON）。
书名：{book.title}
类型：{book.genre}
梗概：{book.logline}
世界观：{world_text}
人物：{chars_text}

## 叙事逻辑观（大纲须落实以下原则，与梗概因果链一致）
{narrative_logic_text}

{count_rule}

## 大纲质量要求
- 每章核心事件须推动人物抉择或关系变化，禁止为凑爽点而堆梗。
- 情绪曲线要有具体情感落点（在意、屈辱、燃、释然等），非空泛标签。
- 避免套路化分章（连续多章同一类型打脸/升级）。

每章需包含：title、core_events（2–4条，写清「谁为何做了什么、后果如何」）、shuangdian_type、emotion_curve（3–5个具体情绪节点）、target_words（建议3000左右）。

输出格式（仅 JSON，无其它文字）：
{{"volumes":[{{"title":"卷名","chapters":[{{"title":"章名","core_events":[],"shuangdian_type":"","emotion_curve":[],"target_words":3000}}]}}]}}"""


async def generate_outline_for_book(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    chapter_count: int | None = None,
) -> int:
    if chapter_count is not None:
        if chapter_count < MIN_CHAPTER_COUNT or chapter_count > MAX_CHAPTER_COUNT:
            raise ValueError(
                f"chapter_count 须在 {MIN_CHAPTER_COUNT}–{MAX_CHAPTER_COUNT} 之间"
            )

    book_r = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    world_r = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    world = world_r.scalar_one_or_none()
    char_r = await db.execute(select(Character).where(Character.book_id == book_id))
    chars = char_r.scalars().all()

    logic = await ensure_narrative_logic(db, book)
    logic_text = format_narrative_logic_text(logic)

    settings = get_settings()
    router = ModelRouter(settings.resolved_model_config_path())
    prompt = _build_outline_prompt(book, world, [c.name for c in chars], chapter_count, logic_text)
    resp = await router.complete(
        TaskType.OUTLINE_EXPAND,
        [{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )
    data = json.loads(resp.content)
    order = 0
    for vi, vol in enumerate(data.get("volumes", [])):
        if chapter_count is not None and order >= chapter_count:
            break
        v = Volume(book_id=book_id, title=vol.get("title", f"第{vi+1}卷"), order_index=vi)
        db.add(v)
        await db.flush()
        chapters = vol.get("chapters", [])
        if chapter_count is not None:
            chapters = chapters[: max(0, chapter_count - order)]
        for ch_data in chapters:
            if chapter_count is not None and order >= chapter_count:
                break
            order += 1
            ch = Chapter(
                book_id=book_id,
                volume_id=v.id,
                order_index=order,
                title=ch_data.get("title", f"第{order}章"),
                outline_snapshot={
                    "core_events": ch_data.get("core_events", []),
                    "shuangdian_type": ch_data.get("shuangdian_type", ""),
                    "emotion_curve": ch_data.get("emotion_curve", []),
                    "target_words": ch_data.get("target_words", 3000),
                },
            )
            db.add(ch)
    await db.flush()
    return order
