import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, Character, User
from app.services.character_roster import clear_story_cast, ensure_story_cast
from webnovel_shared.schemas import CharacterOut

router = APIRouter(prefix="/books/{book_id}/characters", tags=["characters"])


@router.get("", response_model=list[CharacterOut])
async def list_characters(
    book_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Book).where(Book.id == book_id)
    if user.role != "admin":
        query = query.where(Book.user_id == user.id)
    book_r = await db.execute(query)
    if not book_r.scalar_one_or_none():
        raise HTTPException(404, "Book not found")
    result = await db.execute(select(Character).where(Character.book_id == book_id))
    return [
        CharacterOut(
            id=c.id,
            book_id=c.book_id,
            name=c.name,
            appearance=c.appearance,
            personality_tags=c.personality_tags or [],
            goals=c.goals,
            golden_finger=c.golden_finger,
            weaknesses=c.weaknesses,
            relations=c.relations or [],
        )
        for c in result.scalars().all()
    ]


@router.post("/bootstrap", response_model=list[CharacterOut])
async def bootstrap_characters(
    book_id: uuid.UUID,
    replace: bool = Query(False, description="为 true 时清空现有人物后重新抽取"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Book).where(Book.id == book_id)
    if user.role != "admin":
        query = query.where(Book.user_id == user.id)
    book_r = await db.execute(query)
    if not book_r.scalar_one_or_none():
        raise HTTPException(404, "Book not found")
    if replace:
        await clear_story_cast(db, book_id)
    chars = await ensure_story_cast(db, book_id)
    return [
        CharacterOut(
            id=c.id,
            book_id=c.book_id,
            name=c.name,
            appearance=c.appearance,
            personality_tags=c.personality_tags or [],
            goals=c.goals,
            golden_finger=c.golden_finger,
            weaknesses=c.weaknesses,
            relations=c.relations or [],
        )
        for c in chars
    ]
