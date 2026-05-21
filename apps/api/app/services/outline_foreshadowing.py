"""伏笔：规范化、LLM 生成与落库。

生成来源（三路径）：
1. **一次性全书大纲**（`outline_generate.generate_outline_for_book`）：与分卷章纲同一次 LLM，
   从响应 JSON 的 `foreshadowings` 字段解析。
2. **分阶段大纲计划**（`outline_plan.generate_outline_plan_step`）：全部阶段完成后，
   调用 `refresh_book_foreshadowings` 单独请求 `outline_foreshadowings.j2`。
3. **大纲修订**（`outline_revision.revise_outline_for_book`）：修订 prompt 附带 `foreshadowings`；
   全书修订用 `replace_book_foreshadowings`，局部修订用 `merge_tail_foreshadowings`。
"""

from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models import Book
    from app.services.outline_arc_plan import ChapterArc
    from webnovel_model_router import ModelRouter

logger = logging.getLogger(__name__)

FORESHADOWING_LLM_TEMPERATURE = 0.35


def normalize_foreshadowing_entries(data: dict) -> list[dict]:
    raw = data.get("foreshadowings")
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        desc = (item.get("description") or item.get("desc") or "").strip()
        if not desc:
            continue
        importance = str(item.get("importance") or "medium").lower()
        if importance not in ("high", "medium", "low"):
            importance = "medium"
        plant_idx = item.get("plant_chapter_index") or item.get("chapter_index")
        try:
            plant_idx = int(plant_idx) if plant_idx is not None else None
        except (TypeError, ValueError):
            plant_idx = None
        if plant_idx is not None and plant_idx < 1:
            plant_idx = None
        out.append(
            {
                "description": desc[:2000],
                "importance": importance,
                "plant_chapter_index": plant_idx,
            }
        )
    return out


async def generate_foreshadowings_for_plan(
    router: ModelRouter,
    book: Book,
    *,
    chapter_count: int,
    arcs: list[ChapterArc],
    logic_text: str,
) -> list[dict]:
    """按阶段结构与叙事逻辑，单独 LLM 生成全书级伏笔（3–8 条）。"""
    from app.services.outline_arc_plan import normalize_arcs_for_generation
    from app.services.outline_llm import call_outline_llm
    from webnovel_prompts import PromptTemplate, render_template

    normalized = normalize_arcs_for_generation(arcs)
    prompt = render_template(
        PromptTemplate.OUTLINE_FORESHADOWINGS,
        title=book.title,
        logline=book.logline,
        narrative_logic_text=logic_text,
        chapter_count=chapter_count,
        chapter_arcs=normalized,
    )
    try:
        data = await call_outline_llm(router, prompt, temperature=FORESHADOWING_LLM_TEMPERATURE)
        return normalize_foreshadowing_entries(data)
    except Exception as e:
        logger.warning("foreshadowing plan failed: %s", e)
        return []


async def persist_outline_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    foreshadowing_defs: list[dict],
) -> int:
    from sqlalchemy import select

    from app.models import Chapter, Foreshadowing

    if not foreshadowing_defs:
        return 0
    result = await db.execute(
        select(Chapter.id, Chapter.order_index)
        .where(Chapter.book_id == book_id)
        .order_by(Chapter.order_index)
    )
    by_order = {row.order_index: row.id for row in result.all()}
    max_order = max(by_order.keys()) if by_order else 0
    created = 0
    for fd in foreshadowing_defs:
        plant_id = None
        idx = fd.get("plant_chapter_index")
        if idx is not None and max_order and 1 <= idx <= max_order:
            plant_id = by_order.get(idx)
        db.add(
            Foreshadowing(
                book_id=book_id,
                description=fd["description"],
                importance=fd["importance"],
                status="open",
                planted_chapter_id=plant_id,
            )
        )
        created += 1
    await db.flush()
    return created


async def refresh_book_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    router: ModelRouter,
    book: Book,
    *,
    chapter_count: int,
    arcs: list[ChapterArc],
    logic_text: str,
) -> int:
    """清空本书伏笔后，按计划结构重新生成并落库。"""
    from sqlalchemy import delete

    from app.models import Foreshadowing

    await db.execute(delete(Foreshadowing).where(Foreshadowing.book_id == book_id))
    defs = await generate_foreshadowings_for_plan(
        router,
        book,
        chapter_count=chapter_count,
        arcs=arcs,
        logic_text=logic_text,
    )
    return await persist_outline_foreshadowings(db, book_id, defs)


async def merge_tail_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    data: dict,
    from_order_index: int,
) -> int:
    """保留已回收 / 埋设早于修订起点的伏笔，替换尾部开放伏笔。"""
    from sqlalchemy import delete, select

    from app.models import Chapter, Foreshadowing

    ch_r = await db.execute(
        select(Chapter.id, Chapter.order_index).where(Chapter.book_id == book_id)
    )
    by_id = {row.id: row.order_index for row in ch_r.all()}
    fs_r = await db.execute(select(Foreshadowing).where(Foreshadowing.book_id == book_id))
    existing = list(fs_r.scalars().all())
    keep_ids: list[uuid.UUID] = []
    for fs in existing:
        if fs.status == "resolved":
            keep_ids.append(fs.id)
            continue
        planted = fs.planted_chapter_id
        if planted and by_id.get(planted, 0) < from_order_index:
            keep_ids.append(fs.id)
    delete_ids = [fs.id for fs in existing if fs.id not in keep_ids]
    if delete_ids:
        await db.execute(delete(Foreshadowing).where(Foreshadowing.id.in_(delete_ids)))
        await db.flush()
    defs = normalize_foreshadowing_entries(data)
    tail_defs = []
    for fd in defs:
        idx = fd.get("plant_chapter_index")
        if idx is not None and idx < from_order_index:
            continue
        tail_defs.append(fd)
    if not tail_defs:
        return 0
    return await persist_outline_foreshadowings(db, book_id, tail_defs)


async def replace_book_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    data: dict,
) -> int:
    from sqlalchemy import delete

    from app.models import Foreshadowing

    defs = normalize_foreshadowing_entries(data)
    if not defs:
        return 0
    await db.execute(delete(Foreshadowing).where(Foreshadowing.book_id == book_id))
    await db.flush()
    return await persist_outline_foreshadowings(db, book_id, defs)
