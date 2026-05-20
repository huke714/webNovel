"""分阶段大纲计划：解析规划、按阶段单独生成，避免一次性 LLM 超时。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter, Character, Foreshadowing, Volume, WorldSetting
from app.services.character_roster import (
    ensure_story_cast,
    format_character_roster,
    get_protagonist_name,
)
from app.services.narrative_logic import ensure_narrative_logic, format_narrative_logic_text
from app.services.novel_rule_engine import enrich_outline_with_chapter_card, get_novel_config
from app.services.outline_arc_plan import (
    ChapterArc,
    arcs_from_plan_steps,
    arcs_to_metadata,
    build_stage_isolation_block,
    build_stage_user_feedback,
    chapter_arc_from_metadata,
    rebalance_arcs_to_target,
    sanitize_extra_feedback_for_stage,
    strip_arc_lines,
)
from app.services.outline_arc_split import split_arcs_with_ai
from app.services.outline_manage import (
    clear_chapters_from_order,
    clear_chapters_in_range,
    clear_outline,
    prune_empty_volumes,
)
from app.services.router_factory import get_model_router
from app.workflows.outline.chapter_defs import (
    MAX_CHAPTER_COUNT,
    MIN_CHAPTER_COUNT,
    generate_arc_chapter_defs,
    sanitize_chapter_outline,
)
from app.workflows.outline.foreshadowing import (
    generate_foreshadowings_for_plan,
    persist_outline_foreshadowings,
)
from webnovel_model_router import ModelRouter

PLAN_META_KEY = "outline_plan"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _step_dict(arc: ChapterArc, index: int, *, status: str = "pending") -> dict[str, Any]:
    step: dict[str, Any] = {
        "index": index,
        "start": arc.start,
        "end": arc.end,
        "theme": arc.theme,
        "chapter_count": arc.chapter_count,
        "status": status,
        "generated_at": None,
    }
    if arc.milestones:
        step["milestones"] = list(arc.milestones)
    if arc.closing_hook:
        step["closing_hook"] = arc.closing_hook
    return step


def build_plan_steps(arcs: list[ChapterArc], target: int) -> list[dict[str, Any]]:
    normalized = rebalance_arcs_to_target(arcs, target)
    return [_step_dict(arc, i + 1) for i, arc in enumerate(normalized)]


def get_stored_outline_plan(book: Book) -> dict[str, Any] | None:
    meta = book.metadata_ or {}
    plan = meta.get(PLAN_META_KEY)
    return plan if isinstance(plan, dict) else None


def save_outline_plan(book: Book, plan: dict[str, Any]) -> None:
    meta = dict(book.metadata_ or {})
    meta[PLAN_META_KEY] = plan
    meta["target_chapter_count"] = plan.get("target_chapter_count")
    arcs_meta = plan.get("arcs")
    if isinstance(arcs_meta, list):
        meta["chapter_arcs"] = arcs_meta
    book.metadata_ = meta


async def max_chapter_order(db: AsyncSession, book_id: uuid.UUID) -> int:
    result = await db.execute(
        select(func.max(Chapter.order_index)).where(Chapter.book_id == book_id)
    )
    return int(result.scalar() or 0)


async def sync_plan_step_statuses(db: AsyncSession, book_id: uuid.UUID, plan: dict[str, Any]) -> dict[str, Any]:
    """根据库中已有章节更新各阶段完成状态。"""
    max_order = await max_chapter_order(db, book_id)
    steps = plan.get("steps")
    if not isinstance(steps, list):
        return plan
    for step in steps:
        if not isinstance(step, dict):
            continue
        end = int(step.get("end") or 0)
        if max_order >= end and end > 0:
            step["status"] = "done"
        elif step.get("status") != "done":
            step["status"] = "pending"
    plan["max_generated_order"] = max_order
    return plan


async def create_outline_plan(
    db: AsyncSession,
    book: Book,
    *,
    chapter_count: int,
    user_feedback: str = "",
) -> dict[str, Any]:
    target = chapter_count
    if target < MIN_CHAPTER_COUNT or target > MAX_CHAPTER_COUNT:
        raise ValueError(f"目标章节数须在 {MIN_CHAPTER_COUNT}–{MAX_CHAPTER_COUNT} 之间")

    world_r = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book.id))
    world = world_r.scalar_one_or_none()
    logic = await ensure_narrative_logic(db, book)
    logic_text = format_narrative_logic_text(logic)

    router = get_model_router()
    parsed = await split_arcs_with_ai(
        router,
        book,
        world,
        narrative_logic_text=logic_text,
        chapter_count=target,
        user_feedback=user_feedback,
    )
    plan_arcs = rebalance_arcs_to_target(parsed, target)
    extra = strip_arc_lines((user_feedback or "").strip())
    plan: dict[str, Any] = {
        "target_chapter_count": target,
        "extra_feedback": extra,
        "arcs": arcs_to_metadata(plan_arcs),
        "steps": build_plan_steps(plan_arcs, target),
        "created_at": _utc_now_iso(),
        "updated_at": _utc_now_iso(),
    }
    plan = await sync_plan_step_statuses(db, book.id, plan)
    save_outline_plan(book, plan)
    await db.flush()
    return plan


async def _load_existing_defs(db: AsyncSession, book_id: uuid.UUID, before_order: int) -> list[dict]:
    result = await db.execute(
        select(Chapter)
        .where(Chapter.book_id == book_id, Chapter.order_index < before_order)
        .order_by(Chapter.order_index)
    )
    defs: list[dict] = []
    for ch in result.scalars().all():
        snap = ch.outline_snapshot or {}
        defs.append(
            {
                "title": ch.title or f"第{ch.order_index}章",
                "core_events": snap.get("core_events") or [],
                "shuangdian_type": snap.get("shuangdian_type") or "",
                "emotion_curve": snap.get("emotion_curve") or [],
                "target_words": snap.get("target_words") or 3000,
            }
        )
    return defs


async def _persist_arc_volume(
    db: AsyncSession,
    book_id: uuid.UUID,
    arc: ChapterArc,
    chapter_defs: list[dict],
    names: list[str],
    protagonist: str,
) -> int:
    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one()
    novel_config = get_novel_config(book)
    vol_count_r = await db.execute(
        select(func.count()).select_from(Volume).where(Volume.book_id == book_id)
    )
    vol_idx = int(vol_count_r.scalar() or 0)
    vol_title = (arc.theme[:80] if arc.theme else f"第{arc.start}–{arc.end}章") or f"第{vol_idx + 1}卷"
    vol = Volume(book_id=book_id, title=vol_title, order_index=vol_idx)
    db.add(vol)
    await db.flush()

    order = arc.start
    for ch_data in chapter_defs:
        clean = sanitize_chapter_outline(ch_data, names, protagonist)
        ch = Chapter(
            book_id=book_id,
            volume_id=vol.id,
            order_index=order,
            title=clean["title"] or f"第{order}章",
        )
        ch.outline_snapshot = enrich_outline_with_chapter_card(
            book,
            ch,
            {
                "core_events": clean["core_events"],
                "shuangdian_type": clean["shuangdian_type"],
                "emotion_curve": clean["emotion_curve"],
                "target_words": clean["target_words"],
                "conflict": clean["conflict"],
                "gain": clean["gain"],
                "hook": clean["hook"],
                "forbidden": clean["forbidden"],
                "rule_tags": clean["rule_tags"],
            },
            config=novel_config,
        )
        db.add(ch)
        order += 1
    await db.flush()
    return len(chapter_defs)


async def _clear_for_stage_generation(
    db: AsyncSession,
    book_id: uuid.UUID,
    arc: ChapterArc,
    *,
    preserve_prior_chapters: bool,
    clear_before_first: bool,
) -> int:
    """清理待生成阶段占用的章节；返回删除的章节数。"""
    if preserve_prior_chapters:
        removed = await clear_chapters_in_range(db, book_id, arc.start, arc.end)
        await prune_empty_volumes(db, book_id)
        return removed
    if arc.start == 1 and clear_before_first:
        return await clear_outline(db, book_id)
    removed = await clear_chapters_from_order(db, book_id, arc.start)
    await prune_empty_volumes(db, book_id)
    return removed


async def generate_outline_plan_step(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
    step_index: int,
    *,
    preserve_prior_chapters: bool = True,
    clear_before_first: bool = True,
    refresh_foreshadowings_on_complete: bool = True,
) -> dict[str, Any]:
    if step_index < 1:
        raise ValueError("阶段序号须 ≥ 1")

    book_r = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    plan = get_stored_outline_plan(book)
    if not plan:
        raise ValueError("请先在「大纲」页设定章节数并「AI 拆分阶段计划」")

    steps = plan.get("steps")
    if not isinstance(steps, list) or step_index > len(steps):
        raise ValueError(f"无效的阶段序号（当前共 {len(steps) if isinstance(steps, list) else 0} 个阶段）")

    step = steps[step_index - 1]
    arc_meta = step if isinstance(step, dict) else {}
    arc = chapter_arc_from_metadata(arc_meta) or ChapterArc(
        int(step["start"]),
        int(step["end"]),
        str(step.get("theme") or ""),
    )
    if arc.start < 1 or arc.end < arc.start:
        raise ValueError("阶段章节范围无效")

    max_order = await max_chapter_order(db, book_id)
    if arc.start > 1 and max_order < arc.start - 1:
        prev = step_index - 1
        raise ValueError(
            f"请先完成阶段 {prev}（当前大纲仅到第 {max_order} 章，本阶段需从第 {arc.start} 章起）"
        )

    prior_count = max(0, arc.start - 1)
    removed_in_stage = await _clear_for_stage_generation(
        db,
        book_id,
        arc,
        preserve_prior_chapters=preserve_prior_chapters,
        clear_before_first=clear_before_first,
    )

    await ensure_story_cast(db, book_id)
    char_r = await db.execute(select(Character).where(Character.book_id == book_id))
    chars = list(char_r.scalars().all())
    roster = format_character_roster(chars, book)
    protagonist = get_protagonist_name(book, chars)
    names = [c.name for c in chars if c.name]

    logic = await ensure_narrative_logic(db, book)
    logic_text = format_narrative_logic_text(logic)

    existing_defs = await _load_existing_defs(db, book_id, arc.start)
    extra_feedback = str(plan.get("extra_feedback") or "")
    all_arcs = arcs_from_plan_steps(steps if isinstance(steps, list) else [])
    if not all_arcs:
        arcs_meta = plan.get("arcs")
        if isinstance(arcs_meta, list):
            all_arcs = [a for m in arcs_meta if (a := chapter_arc_from_metadata(m))]
    prior_arcs = [a for a in all_arcs if a.end < arc.start]
    next_arc = next((a for a in all_arcs if a.start > arc.end), None)
    extra_sanitized = sanitize_extra_feedback_for_stage(extra_feedback, arc, all_arcs)
    isolation_block = build_stage_isolation_block(arc, prior_arcs=prior_arcs, next_arc=next_arc)
    stage_feedback = build_stage_user_feedback(arc, extra_sanitized)

    router = get_model_router()
    arc_defs = await generate_arc_chapter_defs(
        router,
        book,
        arc,
        existing=existing_defs,
        protagonist=protagonist,
        logic_text=logic_text,
        character_roster=roster,
        user_feedback=stage_feedback,
        isolate_stage_context=True,
        stage_isolation_block=isolation_block,
        next_arc=next_arc,
    )

    created = await _persist_arc_volume(db, book_id, arc, arc_defs, names, protagonist)

    step["status"] = "done"
    step["generated_at"] = _utc_now_iso()
    plan["updated_at"] = _utc_now_iso()
    plan = await sync_plan_step_statuses(db, book_id, plan)

    fs_count = 0
    all_done = all(
        isinstance(s, dict) and s.get("status") == "done" for s in (plan.get("steps") or [])
    )
    if all_done and refresh_foreshadowings_on_complete:
        target = int(plan.get("target_chapter_count") or arc.end)
        plan_arcs = [
            a
            for m in (plan.get("arcs") or [])
            if isinstance(m, dict) and (a := chapter_arc_from_metadata(m))
        ]
        await db.execute(delete(Foreshadowing).where(Foreshadowing.book_id == book_id))
        defs = await generate_foreshadowings_for_plan(
            router,
            book,
            chapter_count=target,
            arcs=plan_arcs,
            logic_text=logic_text,
        )
        fs_count = await persist_outline_foreshadowings(db, book_id, defs)
        plan["foreshadowings_count"] = fs_count

    save_outline_plan(book, plan)
    await db.flush()

    total = await max_chapter_order(db, book_id)
    preserved_note = ""
    if preserve_prior_chapters and prior_count > 0:
        preserved_note = f"，已保留前序第 1–{prior_count} 章"
    elif not preserve_prior_chapters and arc.start > 1:
        preserved_note = f"，已清除第 {arc.start} 章及之后全部大纲"
    msg = (
        f"阶段 {step_index} 已生成第 {arc.start}–{arc.end} 章（本阶段 {created} 章"
        f"{preserved_note}）"
    )
    return {
        "message": msg,
        "step_index": step_index,
        "start": arc.start,
        "end": arc.end,
        "generated_count": created,
        "removed_in_stage": removed_in_stage,
        "preserved_prior_count": prior_count if preserve_prior_chapters else 0,
        "preserve_prior_chapters": preserve_prior_chapters,
        "book_chapter_count": total,
        "target_chapter_count": plan.get("target_chapter_count"),
        "plan": plan,
        "all_steps_done": all_done,
        "foreshadowings_count": fs_count,
    }
