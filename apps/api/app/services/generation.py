"""Chapter generation pipeline with thin workflow modules."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.workflows.context_assembler import GenerationPromptBundle

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chapter, GenerationRun
from app.services.character_roster import ensure_story_cast
from app.services.generation_state import merge_generation_meta
from app.services.memory import MemoryService
from app.services.router_factory import get_model_router
from app.vector_store import prompt_hash
from app.workflows.chapter_workflow import apply_generation_result, attach_title_for_slow
from app.workflows.context_assembler import (
    CHAPTER_GENERATE_SYSTEM,
    build_generation_prompt,
    build_regenerate_prompt,
    load_characters,
)
from app.services.narrative_state.foreshadow_resolve import filter_resolve_foreshadowing_ids
from app.workflows.narrative_generation_pipeline import (
    NarrativeGateBlockedError,
    NarrativePrepareResult,
    prepare_narrative_context,
)
from app.workflows.segment_writer import write_chapter_segments
from app.workflows.output_normalizer import (
    format_generation_error,
    parse_chapter_result,
    parse_chapter_result_slow,
)
from webnovel_model_router import ModelRouter
from webnovel_shared.constants import TaskType
from webnovel_shared.schemas import (
    ChapterGenerateRequest,
    ChapterGenerateResult,
    ChapterRegenerateRequest,
)

logger = logging.getLogger(__name__)


def _dump_result_for_jsonb(result: ChapterGenerateResult) -> dict[str, Any]:
    return result.model_dump(mode="json")


def _apply_run_audit(
    run: GenerationRun,
    bundle_retrieved: list[str],
    narrative: NarrativePrepareResult,
) -> None:
    run.retrieved_memory_ids = list(bundle_retrieved)
    run.injected_foreshadowing = list(narrative.injected_foreshadowing)
    run.scene_plan_id = narrative.scene_plan_id
    run.beat_plan_id = narrative.beat_plan_id


class GenerationService:
    def __init__(self, db: AsyncSession, router: ModelRouter | None = None):
        self.db = db
        self.router = router or get_model_router()
        self.memory = MemoryService(db)

    async def generate(
        self,
        chapter_id: uuid.UUID,
        req: ChapterGenerateRequest,
    ) -> ChapterGenerateResult:
        narrative = await self._prepare_narrative_context(chapter_id, force=False)
        bundle = await build_generation_prompt(self.db, self.memory, chapter_id, req, narrative.context)
        bundle.injected_foreshadowing = narrative.injected_foreshadowing
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(bundle.prompt))
        _apply_run_audit(run, bundle.retrieved_memory_ids, narrative)
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="generating",
            run_status="running",
            last_error="",
            scene_plan_id=str(narrative.scene_plan_id) if narrative.scene_plan_id else None,
            beat_plan_id=str(narrative.beat_plan_id) if narrative.beat_plan_id else None,
            nse_repair_attempts=narrative.repair_attempts or None,
        )
        self.db.add(run)
        await self.db.flush()
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            generation_run_id=str(run.id),
        )

        if req.generation_mode == "segmented":
            try:
                content, _segments = await write_chapter_segments(
                    self.db,
                    self.router,
                    chapter_id,
                    narrative_context=narrative.context,
                    contract_extra={
                        "protagonist_name": bundle.critical.get("protagonist_name", ""),
                        "resolve_foreshadowing_ids": [str(i) for i in req.resolve_foreshadowing_ids],
                    },
                )
                result = ChapterGenerateResult(
                    title=bundle.chapter.title or f"第{bundle.chapter.order_index}章",
                    content=content,
                    summary=(content or "")[:200],
                    resolved_foreshadowing_ids=[str(i) for i in req.resolve_foreshadowing_ids],
                )
                result = await self._sanitize_result(bundle, result)
                run.status = "completed"
                run.raw_llm_json = _dump_result_for_jsonb(result)
                await apply_generation_result(
                    self.db,
                    self.memory,
                    self.router,
                    bundle.chapter,
                    bundle.book_id,
                    chapter_id,
                    result,
                    model_id=run.model_id,
                    prompt_hash=run.prompt_hash,
                    slow_brake=req.slow_brake,
                )
                return result
            except Exception as e:
                run.status = "failed"
                raise RuntimeError(format_generation_error(e)) from e

        temps = [0.78, 0.55] if req.mode == "slow_paced" else [0.8, 0.5]
        last_error: Exception | None = None
        for temp in temps:
            try:
                resp = await self.router.complete(
                    TaskType.CHAPTER_GENERATE,
                    [
                        {"role": "system", "content": bundle.system},
                        {"role": "user", "content": bundle.prompt},
                    ],
                    temperature=temp,
                    response_format={"type": "json_object"},
                )
                if req.mode == "slow_paced":
                    result = parse_chapter_result_slow(resp.content, bundle.characters)
                    result = await attach_title_for_slow(
                        self.db,
                        self.router,
                        bundle.chapter,
                        bundle.book_id,
                        result,
                        bundle.critical,
                        req,
                    )
                else:
                    result = parse_chapter_result(resp.content, bundle.characters)
                result = await self._sanitize_result(bundle, result)
                run.status = "completed"
                run.raw_llm_json = _dump_result_for_jsonb(result)
                run.model_id = f"{resp.provider}/{resp.model}"
                run.token_usage = resp.usage
                await apply_generation_result(
                    self.db,
                    self.memory,
                    self.router,
                    bundle.chapter,
                    bundle.book_id,
                    chapter_id,
                    result,
                    model_id=run.model_id,
                    prompt_hash=run.prompt_hash,
                    token_usage=resp.usage,
                    slow_brake=req.slow_brake,
                )
                return result
            except (ValueError, ValidationError):
                run.status = "failed"
                bundle.chapter.generation_meta = merge_generation_meta(
                    bundle.chapter.generation_meta,
                    phase="failed",
                    run_status="failed",
                    last_error="模型返回的数据格式有误",
                )
                raise
            except Exception as e:
                last_error = e
                run.status = "retry"
                bundle.chapter.generation_meta = merge_generation_meta(
                    bundle.chapter.generation_meta,
                    run_status="retry",
                    last_error=str(e),
                )
        run.status = "failed"
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="failed",
            run_status="failed",
            last_error=str(last_error or "章节生成失败"),
        )
        raise RuntimeError(format_generation_error(last_error))

    async def generate_stream(
        self,
        chapter_id: uuid.UUID,
        req: ChapterGenerateRequest,
    ) -> AsyncIterator[str]:
        narrative = await self._prepare_narrative_context(chapter_id, force=False)
        bundle = await build_generation_prompt(self.db, self.memory, chapter_id, req, narrative.context)
        bundle.injected_foreshadowing = narrative.injected_foreshadowing
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(bundle.prompt))
        _apply_run_audit(run, bundle.retrieved_memory_ids, narrative)
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="generating",
            run_status="running",
            last_error="",
            prompt_hash=run.prompt_hash,
            scene_plan_id=str(narrative.scene_plan_id) if narrative.scene_plan_id else None,
            beat_plan_id=str(narrative.beat_plan_id) if narrative.beat_plan_id else None,
            nse_repair_attempts=narrative.repair_attempts or None,
        )
        self.db.add(run)
        await self.db.flush()
        temp = 0.78 if req.mode == "slow_paced" else 0.8
        stream = await self.router.complete(
            TaskType.CHAPTER_GENERATE,
            [
                {"role": "system", "content": bundle.system},
                {"role": "user", "content": bundle.prompt},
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
        narrative = await self._prepare_narrative_context(chapter_id, force=False)
        bundle = await build_regenerate_prompt(self.db, self.memory, chapter_id, req, narrative.context)
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(bundle.prompt))
        ctx = await self.memory.build_context(bundle.book_id, chapter_id)
        _apply_run_audit(run, list(ctx.retrieved_memory_ids), narrative)
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="generating",
            run_status="running",
            last_error="",
            scene_plan_id=str(narrative.scene_plan_id) if narrative.scene_plan_id else None,
            beat_plan_id=str(narrative.beat_plan_id) if narrative.beat_plan_id else None,
            nse_repair_attempts=narrative.repair_attempts or None,
        )
        self.db.add(run)
        await self.db.flush()

        last_error: Exception | None = None
        temp = 0.55 if req.mode == "revise" else 0.75
        for t in [temp, max(0.35, temp - 0.2)]:
            try:
                resp = await self.router.complete(
                    TaskType.CHAPTER_GENERATE,
                    [
                        {"role": "system", "content": CHAPTER_GENERATE_SYSTEM},
                        {"role": "user", "content": bundle.prompt},
                    ],
                    temperature=t,
                    response_format={"type": "json_object"},
                )
                result = parse_chapter_result(resp.content, bundle.characters)
                run.status = "completed"
                run.raw_llm_json = _dump_result_for_jsonb(result)
                run.model_id = f"{resp.provider}/{resp.model}"
                run.token_usage = resp.usage
                bundle.chapter.generation_meta = merge_generation_meta(
                    bundle.chapter.generation_meta,
                    last_regenerate_mode=req.mode,
                    last_user_feedback=req.user_feedback[:500],
                )
                await apply_generation_result(
                    self.db,
                    self.memory,
                    self.router,
                    bundle.chapter,
                    bundle.book_id,
                    chapter_id,
                    result,
                    model_id=run.model_id,
                    prompt_hash=run.prompt_hash,
                    token_usage=resp.usage,
                    slow_brake=False,
                )
                return result
            except (ValueError, ValidationError):
                run.status = "failed"
                bundle.chapter.generation_meta = merge_generation_meta(
                    bundle.chapter.generation_meta,
                    phase="failed",
                    run_status="failed",
                    last_error="模型返回的数据格式有误",
                )
                raise
            except Exception as e:
                last_error = e
                run.status = "retry"
                bundle.chapter.generation_meta = merge_generation_meta(
                    bundle.chapter.generation_meta,
                    run_status="retry",
                    last_error=str(e),
                )
        run.status = "failed"
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="failed",
            run_status="failed",
            last_error=str(last_error or "章节重生成失败"),
        )
        raise RuntimeError(format_generation_error(last_error))

    async def regenerate_stream(
        self,
        chapter_id: uuid.UUID,
        req: ChapterRegenerateRequest,
    ) -> AsyncIterator[str]:
        narrative = await self._prepare_narrative_context(chapter_id, force=False)
        bundle = await build_regenerate_prompt(self.db, self.memory, chapter_id, req, narrative.context)
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(bundle.prompt))
        ctx = await self.memory.build_context(bundle.book_id, chapter_id)
        _apply_run_audit(run, list(ctx.retrieved_memory_ids), narrative)
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="generating",
            run_status="running",
            last_error="",
            prompt_hash=run.prompt_hash,
            last_regenerate_mode=req.mode,
            last_user_feedback=req.user_feedback[:500],
        )
        self.db.add(run)
        await self.db.flush()
        temp = 0.55 if req.mode == "revise" else 0.75
        stream = await self.router.complete(
            TaskType.CHAPTER_GENERATE,
            [
                {"role": "system", "content": CHAPTER_GENERATE_SYSTEM},
                {"role": "user", "content": bundle.prompt},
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
        characters = await load_characters(self.db, chapter.book_id)
        parsed = parse_chapter_result(raw_json, characters)
        run = await self._latest_stream_run(chapter_id)
        if run:
            run.status = "completed"
            run.raw_llm_json = _dump_result_for_jsonb(parsed)
            run.model_id = run.model_id or "stream"
        chapter.generation_meta = merge_generation_meta(
            chapter.generation_meta,
            last_regenerate_mode=req.mode,
            last_user_feedback=req.user_feedback[:500],
        )
        await apply_generation_result(
            self.db,
            self.memory,
            self.router,
            chapter,
            chapter.book_id,
            chapter_id,
            parsed,
            slow_brake=False,
        )
        return parsed

    async def _sanitize_result(
        self,
        bundle: GenerationPromptBundle,
        result: ChapterGenerateResult,
    ) -> ChapterGenerateResult:
        chapter = bundle.chapter
        kept, warnings = await filter_resolve_foreshadowing_ids(
            self.db,
            bundle.book_id,
            chapter.order_index,
            [str(i) for i in result.resolved_foreshadowing_ids],
        )
        result.resolved_foreshadowing_ids = kept
        if warnings:
            chapter.generation_meta = merge_generation_meta(
                chapter.generation_meta,
                narrative_state_post_check={
                    **(chapter.generation_meta or {}).get("narrative_state_post_check", {}),
                    "foreshadow_resolve_warnings": warnings,
                },
            )
        return result

    async def _prepare_narrative_context(
        self,
        chapter_id: uuid.UUID,
        *,
        force: bool = False,
    ) -> NarrativePrepareResult:
        ctx = await self.memory.build_context(
            (await self._chapter_book_id(chapter_id)),
            chapter_id,
        )
        return await prepare_narrative_context(
            self.db,
            self.router,
            chapter_id,
            force=force,
            critical_foreshadowings=ctx.critical.get("foreshadowings"),
        )

    async def _chapter_book_id(self, chapter_id: uuid.UUID) -> uuid.UUID:
        result = await self.db.execute(select(Chapter.book_id).where(Chapter.id == chapter_id))
        return result.scalar_one()

    async def complete_from_stream_buffer(
        self,
        chapter_id: uuid.UUID,
        req: ChapterGenerateRequest,
        raw_json: str,
    ) -> ChapterGenerateResult:
        result = await self.db.execute(select(Chapter).where(Chapter.id == chapter_id))
        chapter = result.scalar_one()
        await ensure_story_cast(self.db, chapter.book_id)
        characters = await load_characters(self.db, chapter.book_id)
        ctx = await self.memory.build_context(chapter.book_id, chapter_id)
        if req.mode == "slow_paced":
            parsed = parse_chapter_result_slow(raw_json, characters)
            parsed = await attach_title_for_slow(
                self.db,
                self.router,
                chapter,
                chapter.book_id,
                parsed,
                ctx.critical,
                req,
            )
        else:
            parsed = parse_chapter_result(raw_json, characters)
        run = await self._latest_stream_run(chapter_id)
        if run:
            run.status = "completed"
            run.raw_llm_json = _dump_result_for_jsonb(parsed)
            run.model_id = run.model_id or "stream"
        await apply_generation_result(
            self.db,
            self.memory,
            self.router,
            chapter,
            chapter.book_id,
            chapter_id,
            parsed,
            slow_brake=req.slow_brake,
        )
        return parsed

    async def _latest_stream_run(self, chapter_id: uuid.UUID) -> GenerationRun | None:
        result = await self.db.execute(
            select(GenerationRun)
            .where(GenerationRun.chapter_id == chapter_id, GenerationRun.status.in_(["running", "retry"]))
            .order_by(GenerationRun.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()


# Re-export for routers that catch narrative gate blocks
__all__ = ["GenerationService", "NarrativeGateBlockedError"]
