import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, User
from app.services.consistency import ConsistencyService
from app.services.generation import GenerationService
from app.services.memory import MemoryService
from app.services.polish import PolishService
from app.services.quality_evaluator import QualityEvaluator
from webnovel_shared.schemas import (
    ChapterGenerateRequest,
    ChapterGenerateResult,
    ChapterOut,
    MemoryContextOut,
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
        ch.outline_snapshot = body["outline_snapshot"]
    if check_consistency and (ch.content or "").strip():
        consistency = ConsistencyService(db)
        await consistency.check_and_persist(ch, ch.book_id, chapter_id, ch.content)
    return _chapter_out(ch)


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


@router.post("/chapters/{chapter_id}/generate")
async def generate_chapter(
    chapter_id: uuid.UUID,
    body: ChapterGenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_chapter_owned(db, chapter_id, user.id)
    svc = GenerationService(db)

    if body.stream:

        async def event_generator():
            buffer = ""
            try:
                async for token in svc.generate_stream(chapter_id, body):
                    buffer += token
                    yield {"event": "token", "data": json.dumps({"token": token})}
                result = await svc.complete_from_stream_buffer(chapter_id, body, buffer)
                yield {"event": "done", "data": result.model_dump_json()}
            except Exception:
                await db.rollback()
                try:
                    fallback = await svc.generate(
                        chapter_id, ChapterGenerateRequest(**{**body.model_dump(), "stream": False})
                    )
                    yield {"event": "done", "data": fallback.model_dump_json()}
                except Exception as e2:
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
