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
from app.services.consistency import ConsistencyService
from app.services.generation_state import merge_generation_meta
from app.services.memory import MemoryService
from webnovel_model_router import ModelRouter
from webnovel_shared.schemas import ChapterGenerateRequest, ChapterGenerateResult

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
) -> None:
    await memory.update_after_generation(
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
    chapter.generation_meta = merge_generation_meta(
        chapter.generation_meta,
        model_id=model_id if model_id is not None else None,
        prompt_hash=prompt_hash if prompt_hash is not None else None,
        token_usage=token_usage if token_usage is not None else None,
        phase="generated",
        run_status="completed",
        last_error="",
    )
    consistency = ConsistencyService(db, router)
    final_text, issues, auto_fixed = await consistency.check_fix_and_persist(
        chapter, book_id, chapter_id, result.content, auto_fix_blocking=True
    )
    result.content = final_text
    chapter.content = final_text
    chapter.generation_meta = merge_generation_meta(
        chapter.generation_meta,
        consistency_auto_fixed=auto_fixed,
        consistency_issues=[i.model_dump() for i in issues],
    )
    result.consistency_issues = issues
    result.consistency_auto_fixed = auto_fixed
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
