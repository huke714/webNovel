from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Book
from app.services.outline_arc_plan import ChapterArc
from app.services.outline_foreshadowing import (
    persist_outline_foreshadowings as _persist_outline_foreshadowings,
)
from app.services.outline_generate import (
    generate_foreshadowings_for_plan as _generate_foreshadowings_for_plan,
)
from webnovel_model_router import ModelRouter


async def generate_foreshadowings_for_plan(
    router: ModelRouter,
    book: Book,
    *,
    chapter_count: int,
    arcs: list[ChapterArc],
    logic_text: str,
) -> list[dict]:
    return await _generate_foreshadowings_for_plan(
        router,
        book,
        chapter_count=chapter_count,
        arcs=arcs,
        logic_text=logic_text,
    )


async def persist_outline_foreshadowings(
    db: AsyncSession,
    book_id: uuid.UUID,
    entries: list[dict],
) -> int:
    return await _persist_outline_foreshadowings(db, book_id, entries)
