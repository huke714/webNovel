import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Chapter, Foreshadowing, User
from webnovel_shared.schemas import ForeshadowingCreate, ForeshadowingOut, ForeshadowingUpdate

router = APIRouter(prefix="/books/{book_id}/foreshadowing", tags=["foreshadowing"])


def _foreshadowing_out(f: Foreshadowing) -> ForeshadowingOut:
    return ForeshadowingOut(
        id=f.id,
        book_id=f.book_id,
        description=f.description,
        status=f.status,
        importance=f.importance,
        planted_chapter_id=f.planted_chapter_id,
        resolved_chapter_id=f.resolved_chapter_id,
    )


async def _assert_book(db: AsyncSession, book_id: uuid.UUID, user_id: uuid.UUID) -> None:
    role_result = await db.execute(select(User.role).where(User.id == user_id))
    query = select(Book).where(Book.id == book_id)
    if role_result.scalar_one_or_none() != "admin":
        query = query.where(Book.user_id == user_id)
    result = await db.execute(query)
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Book not found")


@router.get("", response_model=list[ForeshadowingOut])
async def list_foreshadowing(
    book_id: uuid.UUID,
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _assert_book(db, book_id, user.id)
    q = select(Foreshadowing).where(Foreshadowing.book_id == book_id)
    if status:
        q = q.where(Foreshadowing.status == status)
    result = await db.execute(q.order_by(Foreshadowing.importance.desc()))
    return [_foreshadowing_out(f) for f in result.scalars().all()]


@router.post("", response_model=ForeshadowingOut, status_code=201)
async def create_foreshadowing(
    book_id: uuid.UUID,
    body: ForeshadowingCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _assert_book(db, book_id, user.id)
    if body.planted_chapter_id:
        ch = await db.execute(
            select(Chapter).where(Chapter.id == body.planted_chapter_id, Chapter.book_id == book_id)
        )
        if not ch.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="planted_chapter_id 不属于本书")
    row = Foreshadowing(
        book_id=book_id,
        description=body.description.strip(),
        status=body.status or "open",
        importance=body.importance or "medium",
        planted_chapter_id=body.planted_chapter_id,
    )
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return _foreshadowing_out(row)


@router.patch("/{foreshadowing_id}", response_model=ForeshadowingOut)
async def update_foreshadowing(
    book_id: uuid.UUID,
    foreshadowing_id: uuid.UUID,
    body: ForeshadowingUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _assert_book(db, book_id, user.id)
    result = await db.execute(
        select(Foreshadowing).where(
            Foreshadowing.id == foreshadowing_id,
            Foreshadowing.book_id == book_id,
        )
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Foreshadowing not found")
    if body.description is not None:
        row.description = body.description.strip()
    if body.status is not None:
        row.status = body.status
    if body.importance is not None:
        row.importance = body.importance
    if body.planted_chapter_id is not None:
        if body.planted_chapter_id:
            ch = await db.execute(
                select(Chapter).where(Chapter.id == body.planted_chapter_id, Chapter.book_id == book_id)
            )
            if not ch.scalar_one_or_none():
                raise HTTPException(status_code=400, detail="planted_chapter_id 不属于本书")
        row.planted_chapter_id = body.planted_chapter_id
    if body.resolved_chapter_id is not None:
        if body.resolved_chapter_id:
            ch = await db.execute(
                select(Chapter).where(Chapter.id == body.resolved_chapter_id, Chapter.book_id == book_id)
            )
            if not ch.scalar_one_or_none():
                raise HTTPException(status_code=400, detail="resolved_chapter_id 不属于本书")
        row.resolved_chapter_id = body.resolved_chapter_id
    await db.flush()
    await db.refresh(row)
    return _foreshadowing_out(row)


@router.delete("/{foreshadowing_id}", status_code=204)
async def delete_foreshadowing(
    book_id: uuid.UUID,
    foreshadowing_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _assert_book(db, book_id, user.id)
    result = await db.execute(
        select(Foreshadowing).where(
            Foreshadowing.id == foreshadowing_id,
            Foreshadowing.book_id == book_id,
        )
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Foreshadowing not found")
    await db.delete(row)
