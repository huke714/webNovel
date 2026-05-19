from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, User
from app.services.book_export import build_book_export, chapter_plain, content_disposition_attachment
from webnovel_shared.schemas import ExportRequest

router = APIRouter(prefix="/export", tags=["export"])


@router.post("")
async def export_book(
    body: ExportRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """兼容旧接口：同步导出并返回文件（不再依赖 Celery 队列）。"""
    result = await db.execute(select(Book).where(Book.id == body.book_id, Book.user_id == user.id))
    book = result.scalar_one_or_none()
    if not book:
        raise HTTPException(404, "Book not found")
    ch_result = await db.execute(
        select(Chapter).where(Chapter.book_id == book.id).order_by(Chapter.order_index)
    )
    chapters = [c for c in ch_result.scalars().all() if chapter_plain(c)]
    if not chapters:
        raise HTTPException(400, detail="没有可导出的章节正文")
    fmt = (body.format or "txt").lower()
    if fmt not in ("txt", "md", "docx"):
        raise HTTPException(400, detail="format 须为 txt、md 或 docx")
    try:
        data, filename, media_type = build_book_export(book, chapters, fmt)
    except Exception as e:
        raise HTTPException(500, detail=f"导出失败：{e}") from e
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": content_disposition_attachment(filename)},
    )
