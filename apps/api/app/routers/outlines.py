import uuid

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, User
from app.services.outline_generate import generate_outline_for_book
from app.services.outline_manage import clear_outline, create_starter_chapter

router = APIRouter(prefix="/books/{book_id}/outline", tags=["outlines"])


class ReorderItem(BaseModel):
    chapter_id: uuid.UUID
    order_index: int


class ReorderRequest(BaseModel):
    chapters: list[ReorderItem]


class OutlineGenerateRequest(BaseModel):
    replace: bool = Field(True, description="生成前是否清空现有分卷与章节")
    chapter_count: int | None = Field(
        None,
        ge=5,
        le=200,
        description="目标章节总数（5–200）；不传则由模型自行安排",
    )


class OutlineResetOut(BaseModel):
    message: str
    removed_chapters: int
    starter_chapter_id: uuid.UUID | None = None


class OutlineGenerateOut(BaseModel):
    message: str
    chapter_count: int
    replaced: bool
    target_chapter_count: int | None = None


async def _assert_book(db: AsyncSession, book_id: uuid.UUID, user_id: uuid.UUID) -> Book:
    result = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user_id))
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(404, "Book not found")
    return book


@router.post("/reset", response_model=OutlineResetOut)
async def reset_outline(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """清空本书大纲与全部章节，并创建空白第一章。"""
    await _assert_book(db, book_id, user.id)
    removed = await clear_outline(db, book_id)
    starter = await create_starter_chapter(db, book_id)
    return OutlineResetOut(
        message="outline reset",
        removed_chapters=removed,
        starter_chapter_id=starter.id,
    )


@router.post("/generate", response_model=OutlineGenerateOut)
async def generate_outline(
    book_id: uuid.UUID,
    body: OutlineGenerateRequest = Body(default_factory=OutlineGenerateRequest),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """AI 展开分卷分章大纲。默认先清空现有章节（replace=true）。"""
    await _assert_book(db, book_id, user.id)
    replace = body.replace
    if replace:
        await clear_outline(db, book_id)
    try:
        count = await generate_outline_for_book(
            db, book_id, user.id, chapter_count=body.chapter_count
        )
    except ValueError:
        raise HTTPException(404, "Book not found") from None
    except Exception as e:
        raise HTTPException(502, detail=f"大纲生成失败：{e}") from e
    if count == 0:
        starter = await create_starter_chapter(db, book_id)
        return OutlineGenerateOut(
            message="模型未返回章节，已创建空白第一章",
            chapter_count=1,
            replaced=replace,
            target_chapter_count=body.chapter_count,
        )
    return OutlineGenerateOut(
        message="outline created",
        chapter_count=count,
        replaced=replace,
        target_chapter_count=body.chapter_count,
    )


@router.post("/regenerate", response_model=OutlineGenerateOut)
async def regenerate_outline(
    book_id: uuid.UUID,
    body: OutlineGenerateRequest = Body(default_factory=OutlineGenerateRequest),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """重置并重新 AI 生成大纲（等同 generate replace=true）。"""
    return await generate_outline(
        book_id,
        OutlineGenerateRequest(replace=True, chapter_count=body.chapter_count),
        user,
        db,
    )


@router.patch("/reorder")
async def reorder_chapters(
    book_id: uuid.UUID,
    body: ReorderRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _assert_book(db, book_id, user.id)
    for item in body.chapters:
        result = await db.execute(select(Chapter).where(Chapter.id == item.chapter_id, Chapter.book_id == book_id))
        ch = result.scalar_one_or_none()
        if ch:
            ch.order_index = item.order_index
    return {"updated": len(body.chapters)}
