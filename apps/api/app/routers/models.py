import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models import Book, ModelVersion, User
from webnovel_shared.schemas import ModelVersionOut

router = APIRouter(prefix="/models", tags=["models"])


class ActivateModelRequest(BaseModel):
    model_version_id: uuid.UUID
    book_id: uuid.UUID | None = None


@router.get("/versions", response_model=list[ModelVersionOut])
async def list_versions(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(ModelVersion).order_by(ModelVersion.created_at.desc()))
    return [
        ModelVersionOut(
            id=m.id,
            name=m.name,
            base_model=m.base_model,
            adapter_path=m.adapter_path,
            method=m.method,
            book_id=m.book_id,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m in result.scalars().all()
    ]


@router.post("/activate")
async def activate_model(
    body: ActivateModelRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ModelVersion).where(ModelVersion.id == body.model_version_id))
    mv = result.scalar_one_or_none()
    if not mv:
        raise HTTPException(404, "Model version not found")
    all_mv = await db.execute(select(ModelVersion))
    for m in all_mv.scalars().all():
        m.is_active = m.id == mv.id
    if body.book_id:
        book_r = await db.execute(select(Book).where(Book.id == body.book_id, Book.user_id == user.id))
        book = book_r.scalar_one_or_none()
        if book:
            book.model_version_id = mv.id
    return {"active": str(mv.id), "name": mv.name}
