import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, User
from webnovel_shared.schemas import ExportRequest

router = APIRouter(prefix="/export", tags=["export"])


@router.post("")
async def export_book(
    body: ExportRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Book).where(Book.id == body.book_id, Book.user_id == user.id))
    if not result.scalar_one_or_none():
        raise HTTPException(404, "Book not found")
    from worker.tasks import export_book_task
    task = export_book_task.delay(str(body.book_id), body.format)
    return {"task_id": task.id, "status": "queued"}
