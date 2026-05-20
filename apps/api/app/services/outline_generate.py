"""AI 大纲展开."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter, Character, Volume, WorldSetting
from app.services.character_roster import (
    build_written_chapters_digest,
    ensure_story_cast,
    format_character_roster,
    get_protagonist_name,
)
from app.services.outline_revision import revise_outline_for_book
from app.services.narrative_logic import ensure_narrative_logic, format_narrative_logic_text
from app.services.novel_rule_engine import enrich_outline_with_chapter_card, get_novel_config
from app.services.outline_chapter_sanitize import sanitize_chapter_outline as _sanitize_chapter_outline
from app.services.outline_digest import (
    chapter_has_body as _chapter_has_body,
    chapter_has_prose as _chapter_has_prose,
    format_compact_outline_digest as _format_compact_outline_digest,
    format_current_outline_digest as _format_current_outline_digest,
    placeholder_chapter as _placeholder_chapter,
    summarize_planned_chapters as _summarize_planned_chapters,
)
from app.services.outline_foreshadowing import (
    normalize_foreshadowing_entries as _normalize_foreshadowing_entries,
    persist_outline_foreshadowings as _persist_outline_foreshadowings,
)
from app.services.outline_llm import (
    OUTLINE_ARC_STAGE_SYSTEM as _OUTLINE_ARC_STAGE_SYSTEM,
    OUTLINE_SYSTEM as _OUTLINE_SYSTEM,
    call_outline_llm as _call_outline_llm,
)
from app.services.outline_parsing import (
    flatten_chapters as _flatten_chapters,
)
from app.services.outline_arc_plan import (
    ChapterArc,
    arcs_to_metadata,
    build_arc_count_rule,
    build_arc_stage_directive,
    build_isolated_logline_blurb,
    build_isolated_narrative_logic,
    build_stage_isolation_block,
    build_stage_user_feedback,
    sanitize_extra_feedback_for_stage,
    expand_arcs_to_target,
    normalize_arcs_for_generation,
    sum_normalized_arc_chapters,
)
from app.services.router_factory import get_model_router
from webnovel_model_router import ModelRouter
from webnovel_prompts import PromptTemplate, render_template

logger = logging.getLogger(__name__)

MIN_CHAPTER_COUNT = 5
MAX_CHAPTER_COUNT = 300
SUPPLEMENT_BATCH_SIZE = 15
MAX_SUPPLEMENT_ROUNDS = 30
ARC_BATCH_MAX_ROUNDS = 80
ARC_WHOLE_MAX = 20


def _arc_for_chapter_index(arcs: list[ChapterArc], index: int) -> ChapterArc | None:
    for arc in arcs:
        if arc.start <= index <= arc.end:
            return arc
    return None


def _split_into_volumes(
    chapter_defs: list[dict],
    arcs: list[ChapterArc] | None = None,
) -> list[tuple[str, list[dict]]]:
    n = len(chapter_defs)
    if n == 0:
        return []
    if arcs:
        normalized = normalize_arcs_for_generation(arcs)
        result: list[tuple[str, list[dict]]] = []
        for arc in normalized:
            start_i = max(0, arc.start - 1)
            end_i = min(n, arc.end)
            chunk = chapter_defs[start_i:end_i]
            if not chunk:
                continue
            title = arc.theme[:80] if arc.theme else f"第{arc.start}–{arc.end}章"
            result.append((title, chunk))
        if result:
            return result
    num_vols = min(5, max(1, (n + 9) // 10))
    per = n // num_vols
    rem = n % num_vols
    result: list[tuple[str, list[dict]]] = []
    idx = 0
    for vi in range(num_vols):
        take = per + (1 if vi < rem else 0)
        chunk = chapter_defs[idx : idx + take]
        idx += take
        if chunk:
            result.append((f"第{vi + 1}卷", chunk))
    return result


async def _generate_supplemental_chapters(
    router: ModelRouter,
    book: Book,
    *,
    existing: list[dict],
    start_index: int,
    count: int,
    protagonist: str,
    logic_text: str,
    character_roster: list[dict] | None = None,
    arc: ChapterArc | None = None,
    user_feedback: str = "",
    isolate_stage_context: bool = False,
    stage_isolation_block: str = "",
    next_arc: ChapterArc | None = None,
) -> list[dict]:
    end_index = start_index + count - 1
    arc_stage_directive = (
        build_arc_stage_directive(arc, start_index, end_index, next_arc=next_arc) if arc else ""
    )
    isolated = isolate_stage_context and arc is not None
    logline = (
        build_isolated_logline_blurb(book.logline or "", arc)
        if isolated
        else (book.logline or "")
    )
    narrative = (
        build_isolated_narrative_logic(logic_text, arc) if isolated else logic_text
    )
    prompt = render_template(
        PromptTemplate.OUTLINE_GENERATE_SUPPLEMENT,
        title=book.title,
        genre=book.genre,
        logline=logline,
        stage_isolated=isolated,
        stage_isolation_block=stage_isolation_block if isolated else "",
        existing_summary=_summarize_planned_chapters(existing, isolated=isolated),
        start_index=start_index,
        end_index=end_index,
        chapter_count=count,
        protagonist_name=protagonist,
        character_roster=character_roster or [],
        narrative_logic_text=narrative,
        arc_stage_directive=arc_stage_directive,
        arc_theme=arc.theme if arc else "",
        arc_start=arc.start if arc else start_index,
        arc_end=arc.end if arc else end_index,
        user_feedback=(user_feedback or "").strip(),
    )
    system = (
        _OUTLINE_ARC_STAGE_SYSTEM
        if isolated or arc_stage_directive
        else _OUTLINE_SYSTEM
    )
    last_err: Exception | None = None
    for temp in (0.4, 0.25):
        try:
            data = await _call_outline_llm(
                router,
                prompt,
                temperature=temp,
                expected_chapters=count,
                system_content=system,
            )
            new_chapters = _flatten_chapters(data)
            if len(new_chapters) >= count:
                return new_chapters[:count]
            last_err = ValueError(f"仅返回 {len(new_chapters)} 章，需要 {count} 章")
        except Exception as e:
            last_err = e
            logger.warning("supplemental outline failed temp=%s: %s", temp, e)
    if last_err:
        logger.warning("supplemental outline exhausted: %s", last_err)
    return []


async def _ensure_chapter_defs_count(
    router: ModelRouter,
    book: Book,
    chapter_defs: list[dict],
    target: int,
    *,
    protagonist: str,
    logic_text: str,
    arcs: list[ChapterArc] | None = None,
    user_feedback: str = "",
) -> list[dict]:
    if len(chapter_defs) > target:
        return chapter_defs[:target]

    normalized_arcs = normalize_arcs_for_generation(arcs) if arcs else []
    max_rounds = max(
        MAX_SUPPLEMENT_ROUNDS,
        (target - len(chapter_defs) + SUPPLEMENT_BATCH_SIZE - 1) // SUPPLEMENT_BATCH_SIZE + 2,
    )

    rounds = 0
    while len(chapter_defs) < target and rounds < max_rounds:
        missing = target - len(chapter_defs)
        batch = min(missing, SUPPLEMENT_BATCH_SIZE)
        start_index = len(chapter_defs) + 1
        arc = _arc_for_chapter_index(normalized_arcs, start_index)
        extra = await _generate_supplemental_chapters(
            router,
            book,
            existing=chapter_defs,
            start_index=start_index,
            count=batch,
            protagonist=protagonist,
            logic_text=logic_text,
            arc=arc,
            user_feedback=user_feedback,
        )
        if not extra:
            rounds += 1
            continue
        chapter_defs.extend(extra)
        rounds += 1

    if len(chapter_defs) < target:
        raise ValueError(
            f"续写大纲未完成：已生成 {len(chapter_defs)} 章，目标 {target} 章。"
            "请简化分阶段规划、减少章节数或稍后重试。"
        )
    return chapter_defs[:target]


async def _persist_chapter_defs(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapter_defs: list[dict],
    names: list[str],
    protagonist: str,
    *,
    arcs: list[ChapterArc] | None = None,
) -> int:
    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one()
    novel_config = get_novel_config(book)
    order = 0
    for vi, (vol_title, vol_chapters) in enumerate(_split_into_volumes(chapter_defs, arcs)):
        v = Volume(book_id=book_id, title=vol_title, order_index=vi)
        db.add(v)
        await db.flush()
        for ch_data in vol_chapters:
            order += 1
            clean = _sanitize_chapter_outline(ch_data, names, protagonist)
            ch = Chapter(
                book_id=book_id,
                volume_id=v.id,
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
    await db.flush()
    return order


def _build_outline_prompt(
    book: Book,
    world: WorldSetting | None,
    roster: list[dict],
    protagonist_name: str,
    chapter_count: int | None,
    narrative_logic_text: str,
    written_digest: str,
    user_feedback: str = "",
    *,
    arcs: list[ChapterArc] | None = None,
) -> str:
    if chapter_count is not None and arcs:
        count_rule = build_arc_count_rule(arcs, chapter_count)
    elif chapter_count is not None:
        count_rule = (
            f"【硬性要求】全书章节总数必须恰好为 {chapter_count} 章，分 2–5 卷，各卷章节数大致均衡。"
            f"JSON 中所有卷的 chapters 数组长度之和必须等于 {chapter_count}，不得多也不得少。"
            f"生成前请自检：统计 chapters 总数，确认等于 {chapter_count}。"
        )
    else:
        count_rule = (
            "请根据梗概体量合理安排章节总数，建议 15–40 章；分 2–4 卷，各卷章节数大致均衡。"
        )

    return render_template(
        PromptTemplate.OUTLINE_GENERATE,
        title=book.title,
        genre=book.genre,
        logline=book.logline,
        world_setting=world.era_background if world else "（未设定）",
        protagonist_name=protagonist_name,
        character_roster=roster,
        written_digest=written_digest,
        narrative_logic_text=narrative_logic_text,
        count_rule=count_rule,
        user_feedback=(user_feedback or "").strip(),
    )


async def generate_arc_chapter_defs(
    router: ModelRouter,
    book: Book,
    arc: ChapterArc,
    *,
    existing: list[dict],
    protagonist: str,
    logic_text: str,
    character_roster: list[dict] | None = None,
    user_feedback: str = "",
    isolate_stage_context: bool = True,
    stage_isolation_block: str = "",
    next_arc: ChapterArc | None = None,
) -> list[dict]:
    """为单个分阶段规划生成该阶段全部章节大纲定义。"""
    need = arc.chapter_count
    arc_defs: list[dict] = []
    rounds = 0
    while len(arc_defs) < need and rounds < ARC_BATCH_MAX_ROUNDS:
        remaining = need - len(arc_defs)
        batch_size = (
            remaining if remaining <= ARC_WHOLE_MAX else min(SUPPLEMENT_BATCH_SIZE, remaining)
        )
        start_index = arc.start + len(arc_defs)
        extra = await _generate_supplemental_chapters(
            router,
            book,
            existing=existing + arc_defs,
            start_index=start_index,
            count=batch_size,
            protagonist=protagonist,
            logic_text=logic_text,
            character_roster=character_roster,
            arc=arc,
            user_feedback=user_feedback,
            isolate_stage_context=isolate_stage_context,
            stage_isolation_block=stage_isolation_block,
            next_arc=next_arc,
        )
        if not extra:
            rounds += 1
            continue
        arc_defs.extend(extra[:batch_size])
        rounds += 1
    if len(arc_defs) < need:
        raise ValueError(
            f"阶段「{arc.theme}」（第 {arc.start}–{arc.end} 章）仅生成 {len(arc_defs)}/{need} 章，"
            "请重新拆分阶段或稍后重试。"
        )
    return arc_defs[:need]


async def _generate_outline_by_arcs(
    router: ModelRouter,
    book: Book,
    *,
    arcs: list[ChapterArc],
    chapter_count: int,
    protagonist: str,
    logic_text: str,
    user_feedback: str = "",
) -> list[dict]:
    """按用户分阶段规划逐段生成章节大纲（适合百章长篇）。"""
    normalized = expand_arcs_to_target(arcs, chapter_count)
    chapter_defs: list[dict] = []
    for arc in normalized:
        prior = [a for a in normalized if a.end < arc.start]
        next_arc = next((a for a in normalized if a.start > arc.end), None)
        extra = sanitize_extra_feedback_for_stage(user_feedback, arc, normalized)
        arc_defs = await generate_arc_chapter_defs(
            router,
            book,
            arc,
            existing=chapter_defs,
            protagonist=protagonist,
            logic_text=logic_text,
            user_feedback=build_stage_user_feedback(arc, extra),
            isolate_stage_context=True,
            stage_isolation_block=build_stage_isolation_block(
                arc, prior_arcs=prior, next_arc=next_arc
            ),
            next_arc=next_arc,
        )
        chapter_defs.extend(arc_defs)
    if len(chapter_defs) < chapter_count:
        chapter_defs = await _ensure_chapter_defs_count(
            router,
            book,
            chapter_defs,
            chapter_count,
            protagonist=protagonist,
            logic_text=logic_text,
            arcs=normalized,
            user_feedback=user_feedback,
        )
    if len(chapter_defs) != chapter_count:
        raise ValueError(
            f"分阶段大纲章数不符：已生成 {len(chapter_defs)} 章，目标 {chapter_count} 章"
        )
    return chapter_defs[:chapter_count]


async def _generate_foreshadowings_for_plan(
    router: ModelRouter,
    book: Book,
    *,
    chapter_count: int,
    arcs: list[ChapterArc],
    logic_text: str,
) -> list[dict]:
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
        data = await _call_outline_llm(router, prompt, temperature=0.35)
        return _normalize_foreshadowing_entries(data)
    except Exception as e:
        logger.warning("foreshadowing plan failed: %s", e)
        return []


async def generate_outline_for_book(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    chapter_count: int | None = None,
    user_feedback: str = "",
) -> int:
    feedback = (user_feedback or "").strip()
    effective_count = chapter_count
    if effective_count is not None:
        if effective_count < MIN_CHAPTER_COUNT or effective_count > MAX_CHAPTER_COUNT:
            raise ValueError(
                f"chapter_count 须在 {MIN_CHAPTER_COUNT}–{MAX_CHAPTER_COUNT} 之间"
            )
    plan_arcs: list[ChapterArc] = []

    book_r = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise ValueError("Book not found")

    await ensure_story_cast(db, book_id)

    world_r = await db.execute(select(WorldSetting).where(WorldSetting.book_id == book_id))
    world = world_r.scalar_one_or_none()
    char_r = await db.execute(select(Character).where(Character.book_id == book_id))
    chars = list(char_r.scalars().all())
    roster = format_character_roster(chars, book)
    protagonist = get_protagonist_name(book, chars)
    names = [c.name for c in chars if c.name]
    written_digest = await build_written_chapters_digest(db, book_id)

    logic = await ensure_narrative_logic(db, book)
    logic_text = format_narrative_logic_text(logic)

    router = get_model_router()
    foreshadowing_defs: list[dict] = []

    if plan_arcs and effective_count is not None:
        arc_sum = sum_normalized_arc_chapters(plan_arcs)
        logger.info(
            "outline by arcs book_id=%s chapters=%s arcs=%s arc_sum=%s",
            book_id,
            effective_count,
            len(plan_arcs),
            arc_sum,
        )
        chapter_defs = await _generate_outline_by_arcs(
            router,
            book,
            arcs=plan_arcs,
            chapter_count=effective_count,
            protagonist=protagonist,
            logic_text=logic_text,
            user_feedback=feedback,
        )
        foreshadowing_defs = await _generate_foreshadowings_for_plan(
            router,
            book,
            chapter_count=effective_count,
            arcs=plan_arcs,
            logic_text=logic_text,
        )
    else:
        prompt = _build_outline_prompt(
            book,
            world,
            roster,
            protagonist,
            effective_count,
            logic_text,
            written_digest,
            user_feedback=feedback,
            arcs=None,
        )
        data = await _call_outline_llm(router, prompt)
        chapter_defs = _flatten_chapters(data)
        foreshadowing_defs = _normalize_foreshadowing_entries(data)

        if effective_count is not None:
            chapter_defs = await _ensure_chapter_defs_count(
                router,
                book,
                chapter_defs,
                effective_count,
                protagonist=protagonist,
                logic_text=logic_text,
                arcs=plan_arcs or None,
                user_feedback=feedback,
            )

    if effective_count is not None and len(chapter_defs) != effective_count:
        raise ValueError(
            f"大纲章数未达标：已规划 {len(chapter_defs)} 章，目标 {effective_count} 章。"
            "请检查 API 配置或适当减少目标章节数后重试。"
        )

    if effective_count is not None:
        meta = dict(book.metadata_ or {})
        meta["target_chapter_count"] = effective_count
        if plan_arcs:
            meta["chapter_arcs"] = arcs_to_metadata(plan_arcs)
        if feedback:
            meta["last_outline_user_feedback"] = feedback[:2000]
        book.metadata_ = meta

    order = await _persist_chapter_defs(
        db, book_id, chapter_defs, names, protagonist, arcs=plan_arcs or None
    )
    fs_count = await _persist_outline_foreshadowings(db, book_id, foreshadowing_defs)
    if fs_count:
        logger.info("outline foreshadowings created book_id=%s count=%s", book_id, fs_count)
    return order


def format_compact_outline_digest(
    chapters: list[Chapter],
    volumes: list[Volume],
    *,
    max_chapters: int | None = None,
) -> str:
    """Public compatibility wrapper for compact outline summary."""
    return _format_compact_outline_digest(chapters, volumes, max_chapters=max_chapters)


def sanitize_chapter_outline(
    chapter_data: dict,
    names: list[str],
    protagonist: str,
) -> dict:
    """Public compatibility wrapper for chapter outline cleanup."""
    return _sanitize_chapter_outline(chapter_data, names, protagonist)


async def generate_foreshadowings_for_plan(
    router: ModelRouter,
    book: Book,
    *,
    chapter_count: int,
    arcs: list[ChapterArc],
    logic_text: str,
) -> list[dict]:
    """Public compatibility wrapper for plan-level foreshadowing generation."""
    return await _generate_foreshadowings_for_plan(
        router,
        book,
        chapter_count=chapter_count,
        arcs=arcs,
        logic_text=logic_text,
    )


async def persist_outline_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    entries: list[dict],
) -> int:
    """Public compatibility wrapper for persisting foreshadowings."""
    return await _persist_outline_foreshadowings(db, book_id, entries)
