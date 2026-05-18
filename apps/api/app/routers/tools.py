import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models import Book, InspirationTemplate, User
from webnovel_shared.constants import TaskType
from webnovel_model_router import ModelRouter

router = APIRouter(prefix="/tools", tags=["tools"])


class ConflictIdeasRequest(BaseModel):
    book_id: uuid.UUID
    situation: str


@router.post("/conflict-ideas")
async def conflict_ideas(
    body: ConflictIdeasRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    router = ModelRouter(settings.resolved_model_config_path())
    prompt = f"当前局势：{body.situation}\n请生成3个网文突发事件或反转创意，JSON数组，每项含title和desc。"
    resp = await router.complete(
        TaskType.CONFLICT_IDEAS,
        [{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )
    import json
    return json.loads(resp.content)


@router.get("/inspiration")
async def list_inspiration(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(InspirationTemplate).limit(50))
    return [
        {"id": str(t.id), "category": t.category, "title": t.title, "content": t.content, "tags": t.tags}
        for t in result.scalars().all()
    ]
