from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter, Character, NarrativeStateEvent
from app.workflows.narrative_prompt_format import format_for_prompt
from app.services.book_export import html_to_plain
from app.services.character_roster import ensure_story_cast
from app.services.chapter_stage_context import build_slow_chapter_context
from app.services.memory import MemoryService
from app.services.novel_rule_engine import (
    build_chapter_card,
    format_rule_prompt_block,
    get_novel_config,
)
from webnovel_prompts import PromptTemplate, render_template
from webnovel_shared.schemas import ChapterGenerateRequest, ChapterRegenerateRequest

CHAPTER_GENERATE_SYSTEM = (
    "你是专业网文作者，只输出合法 JSON。"
    "好文深入人心：以人物、行动、情感与代价打动读者，禁止词藻堆砌与套路泛滥。"
    "开篇须多样化，禁止「夜幕如墨」等烂俗起手，禁止与已写章节雷同的第一段。"
)

CHAPTER_SLOW_SYSTEM = (
    "你是职业网文作者，必须严格遵守用户消息中的 Novel Rule Engine 与 Chapter Card。只输出合法 JSON。"
    "写作要求：剧情推进、爽点密度、冲突密度优先；禁止慢热、文艺空描写、无意义情绪铺垫。"
    "必须包含 content 与 summary，不要输出 title 或章标题。"
    "content 内须以「【本章完】」收束。"
)


@dataclass(slots=True)
class GenerationPromptBundle:
    chapter: Chapter
    book_id: uuid.UUID
    prompt: str
    characters: list[Character]
    system: str
    critical: dict
    narrative_context: dict[str, Any]
    retrieved_memory_ids: list[str]
    injected_foreshadowing: list[dict[str, str]]


@dataclass(slots=True)
class RegeneratePromptBundle:
    chapter: Chapter
    book_id: uuid.UUID
    prompt: str
    characters: list[Character]
    narrative_context: dict[str, Any]


async def load_characters(db: AsyncSession, book_id: uuid.UUID) -> list[Character]:
    result = await db.execute(select(Character).where(Character.book_id == book_id))
    return list(result.scalars().all())


async def build_generation_prompt(
    db: AsyncSession,
    memory: MemoryService,
    chapter_id: uuid.UUID,
    req: ChapterGenerateRequest,
    narrative_context: dict[str, Any] | None = None,
) -> GenerationPromptBundle:
    result = await db.execute(select(Chapter).where(Chapter.id == chapter_id))
    chapter = result.scalar_one()
    await ensure_story_cast(db, chapter.book_id)
    ctx = await memory.build_context(chapter.book_id, chapter_id)

    characters = await load_characters(db, chapter.book_id)
    critical = ctx.critical
    outline = chapter.outline_snapshot or {}
    book_r = await db.execute(select(Book).where(Book.id == chapter.book_id))
    book = book_r.scalar_one()
    novel_config = get_novel_config(book)
    chapter_card = build_chapter_card(book, chapter, outline, config=novel_config)
    rule_prompt_block = format_rule_prompt_block(novel_config, chapter_card)
    narrative = narrative_context or {}

    if req.mode == "slow_paced":
        slow_ctx = await build_slow_chapter_context(
            db,
            chapter,
            book,
            critical,
            outline,
            slow_brake=req.slow_brake,
            temp_guidance=req.temp_guidance,
            title_style=req.title_style,
        )
        slow_ctx["rule_prompt_block"] = rule_prompt_block
        slow_ctx["chapter_card"] = chapter_card.model_dump()
        prompt = render_template(
            PromptTemplate.CHAPTER_GENERATE_SLOW,
            **slow_ctx,
            word_count_min=req.word_count_min,
            word_count_max=req.word_count_max,
            narrative_context=narrative,
        )
        system = CHAPTER_SLOW_SYSTEM
    else:
        prompt = render_template(
            PromptTemplate.CHAPTER_GENERATE,
            world_setting=critical.get("world_setting", ""),
            characters=characters,
            character_roster=critical.get("character_roster", []),
            protagonist_name=critical.get("protagonist_name", ""),
            recent_scene_beats=critical.get("recent_scene_beats", []),
            recent_opening_excerpts=critical.get("recent_opening_excerpts", []),
            chapter_order_index=chapter.order_index,
            style_constraints=json.dumps(
                critical.get("style_constraints", {}), ensure_ascii=False
            ),
            active_foreshadowing=critical.get("foreshadowings", []),
            character_states=critical.get("character_states", []),
            recent_summaries=ctx.short_term,
            long_term_memories=ctx.long_term,
            few_shot_examples=ctx.few_shot,
            outline={
                "title_hint": chapter.title or f"第{chapter.order_index}章",
                "core_events": outline.get("core_events", []),
                "shuangdian_type": outline.get("shuangdian_type", ""),
                "emotion_curve": outline.get("emotion_curve", []),
                "conflict": outline.get("conflict", ""),
                "gain": outline.get("gain", ""),
                "hook": outline.get("hook", ""),
            },
            rule_prompt_block=rule_prompt_block,
            chapter_card=chapter_card.model_dump(),
            narrative_context=narrative,
            word_count_min=req.word_count_min,
            word_count_max=req.word_count_max,
            temp_guidance=req.temp_guidance,
            resolve_foreshadowing_ids=[str(i) for i in req.resolve_foreshadowing_ids],
        )
        system = CHAPTER_GENERATE_SYSTEM
    return GenerationPromptBundle(
        chapter=chapter,
        book_id=chapter.book_id,
        prompt=prompt,
        characters=list(characters),
        system=system,
        critical=critical,
        narrative_context=narrative,
        retrieved_memory_ids=list(ctx.retrieved_memory_ids),
        injected_foreshadowing=[],
    )


async def build_regenerate_prompt(
    db: AsyncSession,
    memory: MemoryService,
    chapter_id: uuid.UUID,
    req: ChapterRegenerateRequest,
    narrative_context: dict[str, Any] | None = None,
) -> RegeneratePromptBundle:
    result = await db.execute(select(Chapter).where(Chapter.id == chapter_id))
    chapter = result.scalar_one()
    current = html_to_plain(chapter.content or "").strip()
    if not current:
        raise ValueError("章节正文为空，请先撰写或生成本章后再重新生成")

    mode = req.mode if req.mode in ("revise", "regenerate") else "revise"
    feedback = (req.user_feedback or "").strip()
    if not feedback:
        raise ValueError("请填写修改意见或疑问")

    await ensure_story_cast(db, chapter.book_id)
    ctx = await memory.build_context(chapter.book_id, chapter_id)
    characters = await load_characters(db, chapter.book_id)
    critical = ctx.critical
    outline = chapter.outline_snapshot or {}
    book_r = await db.execute(select(Book).where(Book.id == chapter.book_id))
    book = book_r.scalar_one()
    novel_config = get_novel_config(book)
    chapter_card = build_chapter_card(book, chapter, outline, config=novel_config)
    rule_prompt_block = format_rule_prompt_block(novel_config, chapter_card)
    narrative = dict(narrative_context or {})
    if req.last_mutation_event_id:
        ev_r = await db.execute(
            select(NarrativeStateEvent).where(NarrativeStateEvent.id == req.last_mutation_event_id)
        )
        event = ev_r.scalar_one_or_none()
        if event and event.after_state:
            narrative["mutation_snapshot"] = format_for_prompt({"characters": event.after_state.get("characters", [])})
        else:
            narrative.setdefault("mutation_snapshot", "（未找到 mutation 事件，将使用当前 runtime）")
    prompt = render_template(
        PromptTemplate.CHAPTER_REGENERATE,
        mode=mode,
        user_feedback=feedback,
        current_content=current[:16000],
        world_setting=critical.get("world_setting", ""),
        characters=characters,
        character_roster=critical.get("character_roster", []),
        protagonist_name=critical.get("protagonist_name", ""),
        recent_scene_beats=critical.get("recent_scene_beats", []),
        recent_opening_excerpts=critical.get("recent_opening_excerpts", []),
        chapter_order_index=chapter.order_index,
        style_constraints=json.dumps(critical.get("style_constraints", {}), ensure_ascii=False),
        active_foreshadowing=critical.get("foreshadowings", []),
        character_states=critical.get("character_states", []),
        recent_summaries=ctx.short_term,
        long_term_memories=ctx.long_term,
        outline={
            "title_hint": chapter.title or f"第{chapter.order_index}章",
            "core_events": outline.get("core_events", []),
            "shuangdian_type": outline.get("shuangdian_type", ""),
            "emotion_curve": outline.get("emotion_curve", []),
            "conflict": outline.get("conflict", ""),
            "gain": outline.get("gain", ""),
            "hook": outline.get("hook", ""),
        },
        rule_prompt_block=rule_prompt_block,
        chapter_card=chapter_card.model_dump(),
        narrative_context=narrative,
        word_count_min=req.word_count_min,
        word_count_max=req.word_count_max,
        temp_guidance=(req.temp_guidance or "").strip(),
    )
    return RegeneratePromptBundle(
        chapter=chapter,
        book_id=chapter.book_id,
        prompt=prompt,
        characters=list(characters),
        narrative_context=narrative,
    )
