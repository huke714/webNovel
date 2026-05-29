from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book, Chapter
from app.services.chapter_outline_sync import sync_chapter_outline_from_content
from app.services.chapter_stage_context import build_slow_chapter_context
from app.services.chapter_title import generate_chapter_title_from_content
from app.services.chapter_diagnosis import ChapterDiagnosisService
from app.services.character_graph import CharacterGraphService
from app.services.chapter_diagnosis.issue_utils import (
    compute_health_score,
    diagnosis_to_consistency,
    diagnosis_to_pace,
)
from app.services.generation_state import merge_generation_meta
from app.services.memory import MemoryService
from app.services.narrative_state import PostGenerationConsistencyCheck, StateMutationEngine
from app.services.workbench_records import (
    create_ai_operation,
    save_context_snapshot,
    save_continuity_snapshot,
    save_diagnosis_report,
)
from webnovel_model_router import ModelRouter
from webnovel_shared.schemas import ChapterGenerateRequest, ChapterGenerateResult, PaceMetrics

logger = logging.getLogger(__name__)


async def attach_title_for_slow(
    db: AsyncSession,
    router: ModelRouter,
    chapter: Chapter,
    book_id: uuid.UUID,
    result: ChapterGenerateResult,
    critical: dict[str, Any],
    req: ChapterGenerateRequest,
) -> ChapterGenerateResult:
    book_r = await db.execute(select(Book).where(Book.id == book_id))
    book = book_r.scalar_one_or_none()
    if not book or not (result.content or "").strip():
        result.title = chapter.title or f"第{chapter.order_index}章"
        return result
    try:
        slow_ctx = await build_slow_chapter_context(
            db,
            chapter,
            book,
            critical,
            chapter.outline_snapshot or {},
            slow_brake=req.slow_brake,
            temp_guidance=req.temp_guidance,
            title_style=req.title_style,
        )
        result.title = await generate_chapter_title_from_content(
            router,
            book,
            result.content,
            title_style_hint=slow_ctx.get("title_style_hint", ""),
        )
    except Exception as e:
        logger.warning("chapter title from content failed: %s", e)
        result.title = chapter.title or f"第{chapter.order_index}章"
    return result


async def apply_generation_result(
    db: AsyncSession,
    memory: MemoryService,
    router: ModelRouter,
    chapter: Chapter,
    book_id: uuid.UUID,
    chapter_id: uuid.UUID,
    result: ChapterGenerateResult,
    *,
    model_id: str | None = None,
    prompt_hash: str | None = None,
    token_usage: dict | None = None,
    slow_brake: bool = False,
) -> None:
    await memory.update_after_generation(
        book_id,
        chapter_id,
        result.summary,
        [nf.model_dump(mode="json") for nf in result.new_foreshadowing],
        result.resolved_foreshadowing_ids,
        [u.model_dump(mode="json") for u in result.character_state_updates],
    )
    chapter.title = result.title
    chapter.content = result.content
    chapter.summary = result.summary
    chapter.status = "generated"
    chapter.generation_meta = merge_generation_meta(
        chapter.generation_meta,
        model_id=model_id if model_id is not None else None,
        prompt_hash=prompt_hash if prompt_hash is not None else None,
        token_usage=token_usage if token_usage is not None else None,
        phase="generated",
        run_status="completed",
        last_error="",
    )
    if (chapter.content or "").strip():
        try:
            post_report = await PostGenerationConsistencyCheck(db).validate(chapter, result)
            chapter.generation_meta = merge_generation_meta(
                chapter.generation_meta,
                narrative_state_post_check=post_report.report_data,
            )
            if post_report.status == "blocking":
                messages = [
                    str(i.get("message") or i.get("category") or "")
                    for i in (post_report.report_data or {}).get("issues", [])
                    if i.get("severity") == "block"
                ]
                block_msg = "生成后 NSE 校验阻断状态变更：" + "；".join(messages[:3])
                chapter.generation_meta = merge_generation_meta(
                    chapter.generation_meta,
                    run_status="blocked",
                    last_error=block_msg,
                )
                logger.warning(
                    "narrative state post-check blocked mutation chapter_id=%s: %s",
                    chapter_id,
                    block_msg,
                )
            else:
                await StateMutationEngine(db, router).mutate_after_generation(chapter, result)
        except RuntimeError:
            raise
        except Exception as e:
            logger.warning("narrative state mutation failed chapter_id=%s: %s", chapter_id, e)
    diagnosis = ChapterDiagnosisService(db, router)
    try:
        (
            final_text,
            diag_issues,
            diag_metrics,
            diag_auto_fixed,
            diag_repair_attempts,
        ) = await diagnosis.check_fix_and_persist(
            chapter,
            book_id,
            chapter_id,
            result.content,
            slow_brake=slow_brake,
            auto_fix_blocking=True,
        )
        result.content = final_text
        chapter.content = final_text
        consistency_legacy = [diagnosis_to_consistency(i) for i in diag_issues if i.rule_id.startswith("consistency.")]
        pace_legacy = [diagnosis_to_pace(i) for i in diag_issues if i.rule_id.startswith("pace.")]
        chapter.generation_meta = merge_generation_meta(
            chapter.generation_meta,
            consistency_auto_fixed=diag_auto_fixed,
            consistency_issues=[i.model_dump(mode="json") for i in consistency_legacy],
            pace_auto_fixed=diag_auto_fixed,
            pace_repair_attempts=diag_repair_attempts,
        )
        result.consistency_issues = consistency_legacy
        result.consistency_auto_fixed = diag_auto_fixed
        result.pace_issues = pace_legacy
        result.pace_metrics = PaceMetrics(
            word_count=diag_metrics.word_count,
            conflict_hits=diag_metrics.conflict_hits,
            hook_hits=diag_metrics.hook_hits,
            shuangdian_hits=diag_metrics.shuangdian_hits,
            dialogue_ratio=diag_metrics.dialogue_ratio,
            environment_ratio=diag_metrics.environment_ratio,
            inner_monologue_ratio=diag_metrics.inner_monologue_ratio,
            longest_flat_segment=diag_metrics.longest_flat_segment,
            rule_score=diag_metrics.rule_score,
        )
        result.pace_passed = not any(i.severity == "error" for i in diag_issues)
        result.pace_auto_fixed = diag_auto_fixed
        result.pace_repair_attempts = diag_repair_attempts
        result.diagnosis_issues = diag_issues
        result.diagnosis_metrics = diag_metrics
        result.diagnosis_score = compute_health_score(diag_issues)
        result.diagnosis_passed = result.pace_passed
        result.diagnosis_auto_fixed = diag_auto_fixed
        result.diagnosis_repair_attempts = diag_repair_attempts
    except Exception as e:
        logger.warning("chapter diagnosis failed chapter_id=%s: %s", chapter_id, e)
    if (chapter.content or "").strip():
        try:
            await sync_chapter_outline_from_content(
                db, chapter_id, router=router
            )
        except Exception as e:
            logger.warning(
                "sync chapter outline after generation failed chapter_id=%s: %s",
                chapter_id,
                e,
            )
        try:
            book_r = await db.execute(select(Book).where(Book.id == book_id))
            book = book_r.scalar_one_or_none()
            if book:
                await CharacterGraphService(db, router).update_from_chapter(book, chapter)
        except Exception as e:
            logger.warning("character graph update after generation failed chapter_id=%s: %s", chapter_id, e)
            chapter.generation_meta = merge_generation_meta(
                chapter.generation_meta,
                graph_sync_failed=True,
                last_error=str(e)[:500],
            )
        try:
            async with db.begin_nested():
                operation = await create_ai_operation(
                    db,
                    book_id=book_id,
                    chapter_id=chapter_id,
                    operation_type="chapter_generate",
                    product_label="AI副驾驶写作",
                    status=(chapter.generation_meta or {}).get("state", {}).get("run_status", "completed"),
                    model_id=model_id or "",
                    token_usage=token_usage or {},
                    audit_data={
                        "prompt_hash": prompt_hash or "",
                        "slow_brake": slow_brake,
                        "resolved_foreshadowing_ids": result.resolved_foreshadowing_ids,
                    },
                )
                await save_context_snapshot(db, chapter, operation=operation, source="chapter_generate")
                await save_continuity_snapshot(db, chapter, operation=operation, source="chapter_generate")
                if result.diagnosis_issues and result.diagnosis_metrics:
                    await save_diagnosis_report(
                        db,
                        chapter,
                        issues=result.diagnosis_issues,
                        metrics=result.diagnosis_metrics,
                        summary="AI小说诊断已随章节生成完成",
                        score=int(result.diagnosis_score or compute_health_score(result.diagnosis_issues)),
                        operation=operation,
                        extra={"source": "chapter_generate"},
                    )
        except Exception as e:
            logger.warning("workbench product snapshot after generation failed chapter_id=%s: %s", chapter_id, e)
