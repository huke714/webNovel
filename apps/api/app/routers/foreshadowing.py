import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Foreshadowing, User
from webnovel_shared.schemas import ForeshadowingOut

router = APIRouter(prefix="/books/{book_id}/foreshadowing", tags=["foreshadowing"])


@router.get("", response_model=list[ForeshadowingOut])
async def list_foreshadowing(
    book_id: uuid.UUID,
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(Foreshadowing).where(Foreshadowing.book_id == book_id)
    if status:
        q = q.where(Foreshadowing.status == status)
    result = await db.execute(q.order_by(Foreshadowing.importance.desc()))
    return [
        ForeshadowingOut(
            id=f.id,
            book_id=f.book_id,
            description=f.description,
            status=f.status,
            importance=f.importance,
            planted_chapter_id=f.planted_chapter_id,
            resolved_chapter_id=f.resolved_chapter_id,
        )
        for f in result.scalars().all()
    ]
