"""Chapter generation pipeline with thin workflow modules."""

from __future__ import annotations

import logging
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Chapter, GenerationRun
from app.services.character_roster import ensure_story_cast
from app.services.generation_state import merge_generation_meta
from app.services.memory import MemoryService
from app.services.narrative_state import BeatPlanner, ConsistencyGate, ScenePlanner, StoryRuntimeEngine
from app.services.router_factory import get_model_router
from app.vector_store import prompt_hash
from app.workflows.chapter_workflow import apply_generation_result, attach_title_for_slow
from app.workflows.context_assembler import (
    CHAPTER_GENERATE_SYSTEM,
    build_generation_prompt,
    build_regenerate_prompt,
    load_characters,
)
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


class NarrativeGateBlockedError(RuntimeError):
    def __init__(self, issues: list[dict[str, Any]]):
        self.issues = issues
        summary = "；".join(str(i.get("message") or i.get("category") or "未知问题") for i in issues[:3])
        super().__init__(f"Narrative State Gate 阻断生成：{summary or '请先修复生成前一致性问题'}")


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
        narrative_context = await self._prepare_narrative_context(chapter_id, force=False)
        bundle = await build_generation_prompt(self.db, self.memory, chapter_id, req, narrative_context)
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(bundle.prompt))
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="generating",
            run_status="running",
            last_error="",
        )
        self.db.add(run)
        await self.db.flush()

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
                run.status = "completed"
                run.raw_llm_json = result.model_dump()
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
        narrative_context = await self._prepare_narrative_context(chapter_id, force=False)
        bundle = await build_generation_prompt(self.db, self.memory, chapter_id, req, narrative_context)
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(bundle.prompt))
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="generating",
            run_status="running",
            last_error="",
            prompt_hash=run.prompt_hash,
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
        narrative_context = await self._prepare_narrative_context(chapter_id, force=False)
        bundle = await build_regenerate_prompt(self.db, self.memory, chapter_id, req, narrative_context)
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(bundle.prompt))
        bundle.chapter.generation_meta = merge_generation_meta(
            bundle.chapter.generation_meta,
            phase="generating",
            run_status="running",
            last_error="",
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
                run.raw_llm_json = result.model_dump()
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
        narrative_context = await self._prepare_narrative_context(chapter_id, force=False)
        bundle = await build_regenerate_prompt(self.db, self.memory, chapter_id, req, narrative_context)
        run = GenerationRun(chapter_id=chapter_id, status="running", prompt_hash=prompt_hash(bundle.prompt))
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
            run.raw_llm_json = parsed.model_dump()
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

    async def _prepare_narrative_context(
        self,
        chapter_id: uuid.UUID,
        *,
        force: bool = False,
    ) -> dict[str, Any]:
        runtime = await StoryRuntimeEngine(self.db).load(chapter_id=chapter_id, book_id=(await self._chapter_book_id(chapter_id)), rebuild=force)
        scene_plan = await ScenePlanner(self.db, self.router).plan(chapter_id, runtime.state_data, force=force)
        beat_plan = await BeatPlanner(self.db, self.router).plan(chapter_id, runtime.state_data, scene_plan, force=force)
        gate = await ConsistencyGate(self.db, self.router).validate(
            chapter_id,
            runtime.state_data,
            scene_plan,
            beat_plan,
            force=force,
        )
        if gate.status == "blocking" and not force:
            scene_plan = await ScenePlanner(self.db, self.router).plan(chapter_id, runtime.state_data, force=True)
            beat_plan = await BeatPlanner(self.db, self.router).plan(chapter_id, runtime.state_data, scene_plan, force=True)
            gate = await ConsistencyGate(self.db, self.router).validate(
                chapter_id,
                runtime.state_data,
                scene_plan,
                beat_plan,
                force=True,
            )
        if gate.status == "blocking":
            issues = [i for i in (gate.report_data or {}).get("issues", []) if i.get("severity") == "block"]
            raise NarrativeGateBlockedError(issues)
        fs_graph = (runtime.state_data or {}).get("foreshadow_graph") or {}
        return {
            "runtime_state": json.dumps(runtime.state_data or {}, ensure_ascii=False)[:24000],
            "scene_plan": json.dumps(scene_plan.plan_data or {}, ensure_ascii=False),
            "beat_plan": json.dumps(beat_plan.plan_data or {}, ensure_ascii=False),
            "gate_report": json.dumps(gate.report_data or {}, ensure_ascii=False),
            "arc_recommendations": json.dumps((runtime.state_data or {}).get("arc_recommendations") or [], ensure_ascii=False),
            "foreshadow_recommendations": json.dumps(fs_graph.get("recommendations") or [], ensure_ascii=False),
        }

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
            run.raw_llm_json = parsed.model_dump()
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
