import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models import Book, Chapter, FeedbackAnnotation, User
from webnovel_shared.schemas import FeedbackCreate, FeedbackOut

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut)
async def create_feedback(
    body: FeedbackCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Chapter).join(Book).where(Chapter.id == body.chapter_id, Book.user_id == user.id)
    )
    ch = result.scalar_one_or_none()
    if not ch:
        raise HTTPException(404, "Chapter not found")
    ctx_start = max(0, body.span_start - 200)
    ctx_end = min(len(ch.content), body.span_end + 200)
    fb = FeedbackAnnotation(
        chapter_id=body.chapter_id,
        user_id=user.id,
        rating=body.rating.value,
        span_start=body.span_start,
        span_end=body.span_end,
        comment=body.comment,
        context_window={
            "selected": ch.content[body.span_start : body.span_end],
            "surrounding": ch.content[ctx_start:ctx_end],
            "summary": ch.summary,
        },
    )
    db.add(fb)
    await db.flush()

    settings = get_settings()
    count_result = await db.execute(select(func.count(FeedbackAnnotation.id)))
    total = count_result.scalar() or 0
    if total >= settings.feedback_train_threshold:
        try:
            from worker.tasks import check_feedback_training
            check_feedback_training.delay()
        except Exception:
            pass

    return FeedbackOut(
        id=fb.id,
        chapter_id=fb.chapter_id,
        rating=fb.rating,
        span_start=fb.span_start,
        span_end=fb.span_end,
        comment=fb.comment,
        context_window=fb.context_window,
        created_at=fb.created_at,
    )


@router.get("/chapter/{chapter_id}", response_model=list[FeedbackOut])
async def list_feedback(
    chapter_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(FeedbackAnnotation).where(FeedbackAnnotation.chapter_id == chapter_id)
    )
    return [
        FeedbackOut(
            id=f.id,
            chapter_id=f.chapter_id,
            rating=f.rating,
            span_start=f.span_start,
            span_end=f.span_end,
            comment=f.comment,
            context_window=f.context_window,
            created_at=f.created_at,
        )
        for f in result.scalars().all()
    ]
