"""Chapter generation pipeline with JSON parse, retry, consistency check."""

from __future__ import annotations

import json
import logging
import re
import uuid

logger = logging.getLogger(__name__)
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from webnovel_prompts import render_template
from webnovel_shared.constants import TaskType
from pydantic import ValidationError

from webnovel_shared.schemas import (
    ChapterGenerateRequest,
    ChapterGenerateResult,
    ChapterRegenerateRequest,
)
from app.services.book_export import html_to_plain
from webnovel_model_router import ModelRouter

from app.config import get_settings
from app.models import Chapter, Character, GenerationRun
from app.services.character_roster import ensure_story_cast
from app.models import Book
from app.services.chapter_outline_sync import sync_chapter_outline_from_content
from app.services.chapter_stage_context import build_slow_chapter_context
from app.services.chapter_title import generate_chapter_title_from_content
from app.services.consistency import ConsistencyService
from app.services.memory import MemoryService
from app.vector_store import prompt_hash

CHAPTER_GENERATE_SYSTEM = (
    "你是专业网文作者，只输出合法 JSON。"
    "好文深入人心：以人物、行动、情感与代价打动读者，禁止词藻堆砌与套路泛滥。"
    "开篇须多样化，禁止「夜幕如墨」等烂俗起手，禁止与已写章节雷同的第一段。"
)

CHAPTER_SLOW_SYSTEM = (
    "你是擅长慢节奏、细节与心理刻画的小说作者。只输出合法 JSON。"
    "必须包含 content 与 summary，不要输出 title 或章标题。"
    "content 内须以「【本章完】」收束。"
)


class GenerationService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        settings = get_settings()
        self.router = router or ModelRouter(settings.resolved_model_config_path())
        self.memory = MemoryService(db)

    async def generate(
        self,
        chapter_id: uuid.UUID,
        req: ChapterGenerateRequest,
    ) -> ChapterGenerateResult:
        chapter, book_id, prompt, characters, system, critical = await self._build_prompt(
            chapter_id, req
        )
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(prompt))
        self.db.add(run)
        await self.db.flush()

        temps = [0.65, 0.45] if req.mode == "slow_paced" else [0.8, 0.5]
        last_error: Exception | None = None
        for attempt, temp in enumerate(temps):
            try:
                resp = await self.router.complete(
                    TaskType.CHAPTER_GENERATE,
                    [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=temp,
                    response_format={"type": "json_object"},
                )
                if req.mode == "slow_paced":
                    result = _parse_chapter_result_slow(resp.content, characters)
                    result = await self._attach_title_for_slow(
                        chapter, book_id, result, critical, req
                    )
                else:
                    result = _parse_chapter_result(resp.content, characters)
                run.status = "completed"
                run.raw_llm_json = result.model_dump()
                run.model_id = f"{resp.provider}/{resp.model}"
                run.token_usage = resp.usage
                await self._apply_generation_result(
                    chapter,
                    book_id,
                    chapter_id,
                    result,
                    model_id=run.model_id,
                    prompt_hash=run.prompt_hash,
                    token_usage=resp.usage,
                )
                return result
            except (ValueError, ValidationError):
                run.status = "failed"
                raise
            except Exception as e:
                last_error = e
                run.status = "retry"
        run.status = "failed"
        raise RuntimeError(_format_generation_error(last_error))

    async def generate_stream(
        self,
        chapter_id: uuid.UUID,
        req: ChapterGenerateRequest,
    ) -> AsyncIterator[str]:
        _chapter, _book_id, prompt, _characters, system, _critical = await self._build_prompt(
            chapter_id, req
        )
        temp = 0.65 if req.mode == "slow_paced" else 0.8
        stream = await self.router.complete(
            TaskType.CHAPTER_GENERATE,
            [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            stream=True,
            temperature=temp,
        )
        async for token in stream:
            yield token

    async def regenerate(
        self,
        chapter_id: uuid.UUID,
        req: ChapterRegenerateRequest,
    ) -> ChapterGenerateResult:
        chapter, book_id, prompt, characters = await self._build_regenerate_prompt(chapter_id, req)
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(prompt))
        self.db.add(run)
        await self.db.flush()

        last_error: Exception | None = None
        temp = 0.55 if req.mode == "revise" else 0.75
        for attempt, t in enumerate([temp, max(0.35, temp - 0.2)]):
            try:
                resp = await self.router.complete(
                    TaskType.CHAPTER_GENERATE,
                    [
                        {"role": "system", "content": CHAPTER_GENERATE_SYSTEM},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=t,
                    response_format={"type": "json_object"},
                )
                result = _parse_chapter_result(resp.content, characters)
                run.status = "completed"
                run.raw_llm_json = result.model_dump()
                run.model_id = f"{resp.provider}/{resp.model}"
                run.token_usage = resp.usage
                meta = dict(chapter.generation_meta or {})
                meta["last_regenerate_mode"] = req.mode
                meta["last_user_feedback"] = req.user_feedback[:500]
                chapter.generation_meta = meta
                await self._apply_generation_result(
                    chapter,
                    book_id,
                    chapter_id,
                    result,
                    model_id=run.model_id,
                    prompt_hash=run.prompt_hash,
                    token_usage=resp.usage,
                )
                return result
            except (ValueError, ValidationError):
                run.status = "failed"
                raise
            except Exception as e:
                last_error = e
                run.status = "retry"
        run.status = "failed"
        raise RuntimeError(_format_generation_error(last_error))

    async def regenerate_stream(
        self,
        chapter_id: uuid.UUID,
        req: ChapterRegenerateRequest,
    ) -> AsyncIterator[str]:
        _chapter, _book_id, prompt, _characters = await self._build_regenerate_prompt(chapter_id, req)
        temp = 0.55 if req.mode == "revise" else 0.75
        stream = await self.router.complete(
            TaskType.CHAPTER_GENERATE,
            [
                {"role": "system", "content": CHAPTER_GENERATE_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            stream=True,
            temperature=temp,
        )
        async for token in stream:
            yield token

    async def complete_regenerate_from_stream_buffer(
        self,
        chapter_id: uuid.UUID,
        req: ChapterRegenerateRequest,
        raw_json: str,
    ) -> ChapterGenerateResult:
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        chapter = result.scalar_one()
        await ensure_story_cast(self.db, chapter.book_id)
        characters = await self._load_characters(chapter.book_id)
        parsed = _parse_chapter_result(raw_json, characters)
        meta = dict(chapter.generation_meta or {})
        meta["last_regenerate_mode"] = req.mode
        meta["last_user_feedback"] = req.user_feedback[:500]
        chapter.generation_meta = meta
        await self._apply_generation_result(chapter, chapter.book_id, chapter_id, parsed)
        return parsed

    async def complete_from_stream_buffer(
        self,
        chapter_id: uuid.UUID,
        req: ChapterGenerateRequest,
        raw_json: str,
    ) -> ChapterGenerateResult:
        """解析流式输出的 JSON，归一化角色 ID 并写入数据库。"""
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        chapter = result.scalar_one()
        await ensure_story_cast(self.db, chapter.book_id)
        characters = await self._load_characters(chapter.book_id)
        ctx = await self.memory.build_context(chapter.book_id, chapter_id)
        critical = ctx.critical
        if req.mode == "slow_paced":
            parsed = _parse_chapter_result_slow(raw_json, characters)
            parsed = await self._attach_title_for_slow(
                chapter, chapter.book_id, parsed, critical, req
            )
        else:
            parsed = _parse_chapter_result(raw_json, characters)
        await self._apply_generation_result(chapter, chapter.book_id, chapter_id, parsed)
        return parsed

    async def _attach_title_for_slow(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        result: ChapterGenerateResult,
        critical: dict,
        req: ChapterGenerateRequest,
    ) -> ChapterGenerateResult:
        book_r = await self.db.execute(select(Book).where(Book.id == book_id))
        book = book_r.scalar_one_or_none()
        if not book or not (result.content or "").strip():
            result.title = chapter.title or f"第{chapter.order_index}章"
            return result
        try:
            slow_ctx = await build_slow_chapter_context(
                self.db,
                chapter,
                book,
                critical,
                chapter.outline_snapshot or {},
                slow_brake=req.slow_brake,
                temp_guidance=req.temp_guidance,
                title_style=req.title_style,
            )
            result.title = await generate_chapter_title_from_content(
                self.router,
                book,
                result.content,
                title_style_hint=slow_ctx.get("title_style_hint", ""),
            )
        except Exception as e:
            logger.warning("chapter title from content failed: %s", e)
            result.title = chapter.title or f"第{chapter.order_index}章"
        return result

    async def _load_characters(self, book_id: uuid.UUID) -> list[Character]:
        result = await self.db.execute(select(Character).where(Character.book_id == book_id))
        return list(result.scalars().all())

    async def _apply_generation_result(
        self,
        chapter: Chapter,
        book_id: uuid.UUID,
        chapter_id: uuid.UUID,
        result: ChapterGenerateResult,
        *,
        model_id: str | None = None,
        prompt_hash: str | None = None,
        token_usage: dict | None = None,
    ) -> None:
        await self.memory.update_after_generation(
            book_id,
            chapter_id,
            result.summary,
            [nf.model_dump() for nf in result.new_foreshadowing],
            result.resolved_foreshadowing_ids,
            [u.model_dump() for u in result.character_state_updates],
        )
        chapter.title = result.title
        chapter.content = result.content
        chapter.summary = result.summary
        chapter.status = "generated"
        meta: dict[str, Any] = dict(chapter.generation_meta or {})
        if model_id:
            meta["model_id"] = model_id
        if prompt_hash:
            meta["prompt_hash"] = prompt_hash
        if token_usage:
            meta["token_usage"] = token_usage
        consistency = ConsistencyService(self.db, self.router)
        final_text, issues, auto_fixed = await consistency.check_fix_and_persist(
            chapter, book_id, chapter_id, result.content, auto_fix_blocking=True
        )
        result.content = final_text
        chapter.content = final_text
        meta = dict(chapter.generation_meta or {})
        meta["consistency_auto_fixed"] = auto_fixed
        chapter.generation_meta = meta
        result.consistency_issues = issues
        result.consistency_auto_fixed = auto_fixed
        if (chapter.content or "").strip():
            try:
                await sync_chapter_outline_from_content(
                    self.db, chapter_id, router=self.router
                )
            except Exception as e:
                logger.warning(
                    "sync chapter outline after generation failed chapter_id=%s: %s",
                    chapter_id,
                    e,
                )

    async def _build_prompt(
        self,
        chapter_id: uuid.UUID,
        req: ChapterGenerateRequest,
    ) -> tuple[Chapter, uuid.UUID, str, list[Character], str, dict]:
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        chapter = result.scalar_one()
        await ensure_story_cast(self.db, chapter.book_id)
        ctx = await self.memory.build_context(chapter.book_id, chapter_id)

        characters = await self._load_characters(chapter.book_id)
        critical = ctx.critical
        outline = chapter.outline_snapshot or {}

        if req.mode == "slow_paced":
            book_r = await self.db.execute(select(Book).where(Book.id == chapter.book_id))
            book = book_r.scalar_one()
            slow_ctx = await build_slow_chapter_context(
                self.db,
                chapter,
                book,
                critical,
                outline,
                slow_brake=req.slow_brake,
                temp_guidance=req.temp_guidance,
                title_style=req.title_style,
            )
            prompt = render_template(
                "chapter_generate_slow.j2",
                **slow_ctx,
                word_count_min=req.word_count_min,
                word_count_max=req.word_count_max,
            )
            system = CHAPTER_SLOW_SYSTEM
        else:
            prompt = render_template(
                "chapter_generate.j2",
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
                },
                word_count_min=req.word_count_min,
                word_count_max=req.word_count_max,
                temp_guidance=req.temp_guidance,
                resolve_foreshadowing_ids=[str(i) for i in req.resolve_foreshadowing_ids],
            )
            system = CHAPTER_GENERATE_SYSTEM
        return chapter, chapter.book_id, prompt, list(characters), system, critical

    async def _build_regenerate_prompt(
        self,
        chapter_id: uuid.UUID,
        req: ChapterRegenerateRequest,
    ) -> tuple[Chapter, uuid.UUID, str, list[Character]]:
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        chapter = result.scalar_one()
        current = html_to_plain(chapter.content or "").strip()
        if not current:
            raise ValueError("章节正文为空，请先撰写或生成本章后再重新生成")

        mode = req.mode if req.mode in ("revise", "regenerate") else "revise"
        feedback = (req.user_feedback or "").strip()
        if not feedback:
            raise ValueError("请填写修改意见或疑问")

        await ensure_story_cast(self.db, chapter.book_id)
        ctx = await self.memory.build_context(chapter.book_id, chapter_id)
        characters = await self._load_characters(chapter.book_id)
        critical = ctx.critical
        outline = chapter.outline_snapshot or {}
        prompt = render_template(
            "chapter_regenerate.j2",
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
            },
            word_count_min=req.word_count_min,
            word_count_max=req.word_count_max,
            temp_guidance=(req.temp_guidance or "").strip(),
        )
        return chapter, chapter.book_id, prompt, list(characters)


def _format_generation_error(err: Exception | None) -> str:
    if err is None:
        return "章节生成失败，请稍后重试。"
    msg = str(err)
    if "401" in msg or "Authentication" in msg or "invalid_api_key" in msg.lower():
        return "API Key 无效或未配置。请打开「AI 接入设置」填写并保存有效的 DeepSeek / OpenAI Key 后重试。"
    if "未配置" in msg and "API Key" in msg:
        return msg
    return f"章节生成失败：{msg}"


def _parse_json(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return json.loads(text)


def _character_id_lookup(characters: list[Character]) -> dict[str, uuid.UUID]:
    lookup: dict[str, uuid.UUID] = {}
    for c in characters:
        lookup[str(c.id)] = c.id
        name = c.name.strip()
        if name:
            lookup[name] = c.id
    return lookup


def _resolve_character_id(raw: Any, lookup: dict[str, uuid.UUID]) -> uuid.UUID | None:
    """仅接受本书已录入人物：名称映射或 lookup 中已有的 UUID，拒绝模型编造的占位 ID。"""
    if raw is None:
        return None
    valid_ids = set(lookup.values())
    if not valid_ids:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text in lookup:
        return lookup[text]
    try:
        parsed = uuid.UUID(text)
        if parsed in valid_ids:
            return parsed
    except ValueError:
        pass
    for name, cid in lookup.items():
        if len(name) > 1 and (name in text or text in name):
            return cid
    return None


def _normalize_chapter_data(data: dict[str, Any], characters: list[Character]) -> dict[str, Any]:
    lookup = _character_id_lookup(characters)
    normalized_updates: list[dict[str, Any]] = []
    for upd in data.get("character_state_updates") or []:
        if not isinstance(upd, dict):
            continue
        raw_id = upd.get("character_id") or upd.get("name") or upd.get("character_name")
        cid = _resolve_character_id(raw_id, lookup)
        if cid is None:
            continue
        normalized_updates.append(
            {"character_id": str(cid), "changes": upd.get("changes") if isinstance(upd.get("changes"), dict) else {}}
        )
    data["character_state_updates"] = normalized_updates
    return data


def _drop_invalid_character_updates(
    data: dict[str, Any],
    valid_ids: set[uuid.UUID] | None = None,
) -> dict[str, Any]:
    """丢弃无效或非本书人物的 character_state_updates。"""
    kept: list[dict[str, Any]] = []
    for upd in data.get("character_state_updates") or []:
        if not isinstance(upd, dict):
            continue
        try:
            parsed = uuid.UUID(str(upd.get("character_id", "")))
        except (ValueError, TypeError):
            continue
        if valid_ids is not None and parsed not in valid_ids:
            continue
        kept.append(upd)
    data["character_state_updates"] = kept
    return data


def _parse_chapter_result(content: str, characters: list[Character] | None = None) -> ChapterGenerateResult:
    chars = characters or []
    lookup = _character_id_lookup(chars)
    valid_ids = set(lookup.values())
    data = _parse_json(content)
    data = _normalize_chapter_data(data, chars)
    data = _drop_invalid_character_updates(data, valid_ids)
    return ChapterGenerateResult.model_validate(data)


def _parse_chapter_result_slow(
    content: str, characters: list[Character] | None = None
) -> ChapterGenerateResult:
    chars = characters or []
    lookup = _character_id_lookup(chars)
    valid_ids = set(lookup.values())
    try:
        data = _parse_json(content)
    except ValueError:
        raw = _strip_json_fence(content)
        if "【本章完】" in raw:
            raw = raw.split("【本章完】")[0].strip()
        data = {
            "content": raw,
            "summary": "",
            "new_foreshadowing": [],
            "resolved_foreshadowing_ids": [],
            "character_state_updates": [],
            "emotion_curve_actual": [],
        }
    text = str(data.get("content") or "")
    if "【本章完】" in text:
        text = text.split("【本章完】")[0].strip()
    data["content"] = text
    data.pop("title", None)
    data.setdefault("title", "")
    data.setdefault("summary", "")
    data = _normalize_chapter_data(data, chars)
    data = _drop_invalid_character_updates(data, valid_ids)
    if not (data.get("content") or "").strip():
        raise ValueError("模型未返回章节正文")
    return ChapterGenerateResult.model_validate(data)
