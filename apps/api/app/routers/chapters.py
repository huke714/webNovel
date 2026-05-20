import json
import logging
import uuid

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.auth import get_current_user
from app.database import async_session_factory, get_db
from app.models import Book, Chapter, User
from app.services.book_export import build_chapter_export, content_disposition_attachment
from app.services.chapter_clear import clear_chapter_content_and_sync
from app.services.chapter_outline_sync import sync_chapter_outline_from_content
from app.services.peer_review import review_chapter
from app.services.consistency import ConsistencyService
from app.services.chapter_title import generate_chapter_title_from_content
from app.services.chapter_stage_context import _title_style_hint
from app.services.book_export import html_to_plain
from app.services.generation import GenerationService
from app.config import get_settings
from app.services.router_factory import get_model_router
from app.services.memory import MemoryService
from app.services.polish import PolishService
from app.services.pace_service import PaceService
from app.services.quality_evaluator import QualityEvaluator
from app.services.novel_rule_engine import enrich_outline_with_chapter_card, get_novel_config
from webnovel_shared.schemas import (
    ChapterGenerateRequest,
    ChapterGenerateResult,
    ChapterTitleGenerateOut,
    ChapterClearOut,
    ChapterRegenerateRequest,
    ChapterPeerReviewRequest,
    ChapterOut,
    PeerReviewReport,
    MemoryContextOut,
    PaceReportOut,
    PolishRequest,
    PolishResult,
    QualityReport,
    ChapterAnalytics,
    ConsistencyReportOut,
)

router = APIRouter(tags=["chapters"])


@router.get("/books/{book_id}/chapters", response_model=list[ChapterOut])
async def list_chapters(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _assert_book(db, book_id, user.id)
    result = await db.execute(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.order_index)
    )
    return [_chapter_out(c) for c in result.scalars().all()]


@router.get("/chapters/{chapter_id}", response_model=ChapterOut)
async def get_chapter(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    return _chapter_out(ch)


@router.get("/chapters/{chapter_id}/export")
async def export_chapter(
    chapter_id: uuid.UUID,
    format: str = Query("txt", pattern="^(txt|md|docx)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """导出单章正文为 TXT / Markdown / Word。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    book_r = await db.execute(select(Book).where(Book.id == ch.book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise HTTPException(404, "Book not found")
    try:
        data, filename, media_type = build_chapter_export(book, ch, format)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导出失败：{e}") from e
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": content_disposition_attachment(filename)},
    )


@router.patch("/chapters/{chapter_id}", response_model=ChapterOut)
async def update_chapter(
    chapter_id: uuid.UUID,
    body: dict,
    check_consistency: bool = Query(False, description="保存后自动连贯性校验"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    if "title" in body:
        ch.title = body["title"]
    if "content" in body:
        ch.content = body["content"]
    if "outline_snapshot" in body:
        book_r = await db.execute(select(Book).where(Book.id == ch.book_id))
        book = book_r.scalar_one()
        ch.outline_snapshot = enrich_outline_with_chapter_card(
            book,
            ch,
            body["outline_snapshot"] or {},
            config=get_novel_config(book),
        )
    if check_consistency and (ch.content or "").strip():
        consistency = ConsistencyService(db)
        await consistency.check_and_persist(ch, ch.book_id, chapter_id, ch.content)
    return _chapter_out(ch)


@router.post("/chapters/{chapter_id}/outline/enrich", response_model=ChapterOut)
async def enrich_chapter_outline_endpoint(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    book_r = await db.execute(select(Book).where(Book.id == ch.book_id))
    book = book_r.scalar_one()
    ch.outline_snapshot = enrich_outline_with_chapter_card(
        book,
        ch,
        ch.outline_snapshot or {},
        config=get_novel_config(book),
    )
    await db.flush()
    await db.refresh(ch)
    return _chapter_out(ch)


@router.post("/chapters/{chapter_id}/clear-content", response_model=ChapterClearOut)
async def clear_chapter_content_endpoint(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """清空本章正文，并同步清理摘要、向量记忆、生成记录、人物状态与伏笔关联等。"""
    await _get_chapter_owned(db, chapter_id, user.id)
    try:
        ch, stats = await clear_chapter_content_and_sync(db, chapter_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    await db.refresh(ch)
    return ChapterClearOut(chapter=_chapter_out(ch), stats=stats)


@router.post("/chapters/{chapter_id}/outline/sync-from-content", response_model=ChapterOut)
async def sync_outline_from_content_endpoint(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据本章正文重新提炼大纲，人物名以人物表为准。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    try:
        await sync_chapter_outline_from_content(db, chapter_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"根据正文同步大纲失败：{e}") from e
    await db.refresh(ch)
    return _chapter_out(ch)


@router.post("/chapters/{chapter_id}/title/generate", response_model=ChapterTitleGenerateOut)
async def generate_chapter_title_endpoint(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据本章正文生成章标题（正文确定后使用）。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    content = html_to_plain(ch.content or "")
    if not content.strip():
        raise HTTPException(status_code=400, detail="请先撰写或生成章节正文")
    book_r = await db.execute(select(Book).where(Book.id == ch.book_id))
    book = book_r.scalar_one_or_none()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    router = get_model_router()
    try:
        title = await generate_chapter_title_from_content(
            router,
            book,
            content,
            title_style_hint=_title_style_hint(book.genre or ""),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"标题生成失败：{e}") from e
    ch.title = title
    await db.flush()
    await db.refresh(ch)
    return ChapterTitleGenerateOut(title=title)


@router.post("/chapters/{chapter_id}/consistency-check", response_model=ConsistencyReportOut)
async def consistency_check(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    text = (ch.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="章节正文为空，无法校验")
    consistency = ConsistencyService(db)
    try:
        issues = await consistency.check_and_persist(ch, ch.book_id, chapter_id, ch.content or "")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"连贯性校验失败：{e}") from e
    return ConsistencyReportOut(
        chapter_id=chapter_id,
        issues=issues,
        has_blocking=any(i.severity == "block" for i in issues),
        content=ch.content,
    )


@router.post("/chapters/{chapter_id}/consistency-fix", response_model=ConsistencyReportOut)
async def consistency_fix(
    chapter_id: uuid.UUID,
    auto_apply: bool = Query(True, description="将修订写回章节"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    text = (ch.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="章节正文为空，无法修订")
    consistency = ConsistencyService(db)
    try:
        issues = await consistency.check(ch.book_id, chapter_id, text)
        if not issues:
            await consistency.check_and_persist(ch, ch.book_id, chapter_id, text)
            return ConsistencyReportOut(
                chapter_id=chapter_id, issues=[], has_blocking=False, content=text
            )

        fixed = await consistency.fix(ch.book_id, chapter_id, text, issues)
        auto_fixed = fixed != text
        if auto_apply and auto_fixed:
            ch.content = fixed
            text = fixed
        issues = await consistency.check_and_persist(ch, ch.book_id, chapter_id, text)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"连贯性修订失败（请检查 API Key 或稍后重试）：{e}",
        ) from e
    return ConsistencyReportOut(
        chapter_id=chapter_id,
        issues=issues,
        has_blocking=any(i.severity == "block" for i in issues),
        auto_fixed=auto_fixed and auto_apply,
        content=text if auto_apply else None,
    )


@router.post("/chapters/{chapter_id}/pace-check", response_model=PaceReportOut)
async def pace_check(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    text = (ch.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="章节正文为空，无法校验节奏")
    svc = PaceService(db)
    try:
        issues, metrics = await svc.check_and_persist(ch, ch.book_id, chapter_id, text)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"节奏校验失败：{e}") from e
    return PaceReportOut(
        chapter_id=chapter_id,
        issues=issues,
        metrics=metrics,
        passed=not any(i.severity == "block" for i in issues),
        has_blocking=any(i.severity == "block" for i in issues),
        content=ch.content,
    )


@router.post("/chapters/{chapter_id}/pace-fix", response_model=PaceReportOut)
async def pace_fix(
    chapter_id: uuid.UUID,
    auto_apply: bool = Query(True, description="将节奏修订写回章节"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    text = (ch.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="章节正文为空，无法修订节奏")
    svc = PaceService(db)
    try:
        issues, metrics = await svc.check(ch.book_id, chapter_id, text)
        if not issues:
            await svc.check_and_persist(ch, ch.book_id, chapter_id, text)
            return PaceReportOut(
                chapter_id=chapter_id,
                issues=[],
                metrics=metrics,
                passed=True,
                has_blocking=False,
                content=text,
            )
        fixed = await svc.fix(ch.book_id, chapter_id, text, issues, metrics)
        auto_fixed = fixed != text
        if auto_apply and auto_fixed:
            ch.content = fixed
            text = fixed
        issues, metrics = await svc.check_and_persist(
            ch,
            ch.book_id,
            chapter_id,
            text,
            pace_auto_fixed=auto_fixed and auto_apply,
            repair_attempts=1 if auto_fixed else 0,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"节奏修订失败：{e}") from e
    return PaceReportOut(
        chapter_id=chapter_id,
        issues=issues,
        metrics=metrics,
        passed=not any(i.severity == "block" for i in issues),
        has_blocking=any(i.severity == "block" for i in issues),
        auto_fixed=auto_fixed and auto_apply,
        repair_attempts=1 if auto_fixed else 0,
        content=text if auto_apply else None,
    )


@router.post("/chapters/{chapter_id}/generate")
async def generate_chapter(
    chapter_id: uuid.UUID,
    body: ChapterGenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_chapter_owned(db, chapter_id, user.id)
    svc = GenerationService(db)
    settings = get_settings()

    if body.stream:

        async def event_generator():
            buffer = ""
            try:
                async for token in svc.generate_stream(chapter_id, body):
                    buffer += token
                    yield {"event": "token", "data": json.dumps({"token": token})}
                result = await svc.complete_from_stream_buffer(chapter_id, body, buffer)
                yield {"event": "done", "data": result.model_dump_json()}
            except Exception as e:
                logger.exception("stream generate failed chapter_id=%s", chapter_id)
                await db.rollback()
                if not settings.stream_fallback_enabled:
                    yield {
                        "event": "error",
                        "data": json.dumps(
                            {"message": str(e), "partial": buffer[:500]},
                            ensure_ascii=False,
                        ),
                    }
                    return
                try:
                    async with async_session_factory() as fallback_db:
                        fallback_svc = GenerationService(fallback_db)
                        fallback = await fallback_svc.generate(
                            chapter_id, ChapterGenerateRequest(**{**body.model_dump(), "stream": False})
                        )
                        await fallback_db.commit()
                        yield {"event": "done", "data": fallback.model_dump_json()}
                except Exception as e2:
                    logger.exception("fallback generate failed chapter_id=%s", chapter_id)
                    yield {
                        "event": "error",
                        "data": json.dumps({"message": str(e2), "partial": buffer[:500]}, ensure_ascii=False),
                    }

        return EventSourceResponse(event_generator())

    try:
        return await svc.generate(chapter_id, body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(
            status_code=422,
            detail="模型返回的数据格式有误，请重试生成",
        ) from e
    except Exception as e:
        logger.exception("chapter generate failed chapter_id=%s", chapter_id)
        msg = str(e)
        if "模板 " in msg and "渲染失败" in msg:
            detail = msg
        else:
            detail = f"章节生成失败：{msg}"
        raise HTTPException(status_code=502, detail=detail) from e


@router.post("/chapters/{chapter_id}/regenerate")
async def regenerate_chapter(
    chapter_id: uuid.UUID,
    body: ChapterRegenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """根据作者意见对已有正文重新生成或定向修正。"""
    await _get_chapter_owned(db, chapter_id, user.id)
    svc = GenerationService(db)
    settings = get_settings()

    if body.stream:

        async def event_generator():
            buffer = ""
            try:
                async for token in svc.regenerate_stream(chapter_id, body):
                    buffer += token
                    yield {"event": "token", "data": json.dumps({"token": token})}
                result = await svc.complete_regenerate_from_stream_buffer(chapter_id, body, buffer)
                yield {"event": "done", "data": result.model_dump_json()}
            except Exception as e:
                logger.exception("stream regenerate failed chapter_id=%s", chapter_id)
                await db.rollback()
                if not settings.stream_fallback_enabled:
                    yield {
                        "event": "error",
                        "data": json.dumps(
                            {"message": str(e), "partial": buffer[:500]},
                            ensure_ascii=False,
                        ),
                    }
                    return
                try:
                    async with async_session_factory() as fallback_db:
                        fallback_svc = GenerationService(fallback_db)
                        fallback = await fallback_svc.regenerate(
                            chapter_id,
                            ChapterRegenerateRequest(**{**body.model_dump(), "stream": False}),
                        )
                        await fallback_db.commit()
                        yield {"event": "done", "data": fallback.model_dump_json()}
                except Exception as e2:
                    logger.exception("fallback regenerate failed chapter_id=%s", chapter_id)
                    yield {
                        "event": "error",
                        "data": json.dumps({"message": str(e2), "partial": buffer[:500]}, ensure_ascii=False),
                    }

        return EventSourceResponse(event_generator())

    try:
        return await svc.regenerate(chapter_id, body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValidationError as e:
        raise HTTPException(
            status_code=422,
            detail="模型返回的数据格式有误，请重试",
        ) from e


@router.get("/chapters/{chapter_id}/memory-context", response_model=MemoryContextOut)
async def memory_context(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    mem = MemoryService(db)
    return await mem.build_context(ch.book_id, chapter_id)


@router.post("/chapters/{chapter_id}/polish", response_model=PolishResult)
async def polish_chapter(
    chapter_id: uuid.UUID,
    body: PolishRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_chapter_owned(db, chapter_id, user.id)
    svc = PolishService(db)
    return await svc.polish(body)


@router.post("/chapters/{chapter_id}/peer-review", response_model=PeerReviewReport)
async def chapter_peer_review(
    chapter_id: uuid.UUID,
    body: ChapterPeerReviewRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """多 AI 并行评审本章：各评审模型独立打分并给出修改意见（主创作模型不参与）。"""
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    try:
        return await review_chapter(db, ch, content=body.content if body else None)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"多 AI 评审失败：{e}") from e


@router.get("/chapters/{chapter_id}/quality-report", response_model=QualityReport)
async def quality_report(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    evaluator = QualityEvaluator()
    return await evaluator.llm_evaluate(ch.content or "（空）", chapter_id=chapter_id)


@router.get("/chapters/{chapter_id}/analytics", response_model=ChapterAnalytics)
async def analytics(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ch = await _get_chapter_owned(db, chapter_id, user.id)
    svc = PolishService(db)
    return await svc.analytics(chapter_id, ch.content or "")


async def _assert_book(db: AsyncSession, book_id: uuid.UUID, user_id: uuid.UUID) -> None:
    result = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    if not result.scalar_one_or_none():
        raise HTTPException(404, "Book not found")


async def _get_chapter_owned(db: AsyncSession, chapter_id: uuid.UUID, user_id: uuid.UUID) -> Chapter:
    result = await db.execute(
        select(Chapter).join(Book).where(Chapter.id == chapter_id, Book.user_id == user_id)
    )
    ch = result.scalar_one_or_none()
    if not ch:
        raise HTTPException(404, "Chapter not found")
    return ch


def _chapter_out(ch: Chapter) -> ChapterOut:
    return ChapterOut(
        id=ch.id,
        book_id=ch.book_id,
        volume_id=ch.volume_id,
        order_index=ch.order_index,
        title=ch.title,
        content=ch.content,
        outline_snapshot=ch.outline_snapshot or {},
        generation_meta=ch.generation_meta or {},
        status=ch.status,
        summary=ch.summary or "",
    )
