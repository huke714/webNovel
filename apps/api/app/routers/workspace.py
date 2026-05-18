import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, BookMember, Chapter, User, Workspace
from webnovel_shared.schemas import WorkspaceCreate, BookMemberAssign

router = APIRouter(prefix="/workspaces", tags=["workspace"])


@router.post("")
async def create_workspace(
    body: WorkspaceCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ws = Workspace(name=body.name, owner_id=user.id)
    db.add(ws)
    await db.flush()
    return {"id": str(ws.id), "name": ws.name}


@router.post("/books/{book_id}/members")
async def assign_member(
    book_id: uuid.UUID,
    body: BookMemberAssign,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Book).where(Book.id == book_id, Book.user_id == user.id))
    if not result.scalar_one_or_none():
        raise HTTPException(404, "Book not found")
    member = BookMember(
        book_id=book_id,
        user_id=body.user_id,
        role=body.role,
        assigned_chapter_id=body.chapter_id,
    )
    db.add(member)
    if body.chapter_id:
        ch_result = await db.execute(select(Chapter).where(Chapter.id == body.chapter_id))
        ch = ch_result.scalar_one_or_none()
        if ch:
            ch.assigned_to = body.user_id
    await db.flush()
    return {"id": str(member.id), "role": member.role}
