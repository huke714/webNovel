"""Validate model-selected foreshadowing IDs against the graph."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Foreshadowing
from app.services.narrative_state.foreshadow_graph import build_foreshadow_graph_data


async def filter_resolve_foreshadowing_ids(
    db: AsyncSession,
    book_id: uuid.UUID,
    chapter_order: int,
    raw_ids: list[str],
) -> tuple[list[str], list[dict[str, str]]]:
    graph = await build_foreshadow_graph_data(db, book_id, chapter_order)
    valid = {str(n.get("id") or "") for n in graph.get("nodes") or [] if n.get("status") == "open"}
    result = await db.execute(
        select(Foreshadowing.id).where(Foreshadowing.book_id == book_id, Foreshadowing.status == "open")
    )
    valid.update(str(row[0]) for row in result.all())
    kept: list[str] = []
    warnings: list[dict[str, str]] = []
    for rid in raw_ids:
        text = str(rid).strip()
        if not text:
            continue
        try:
            uuid.UUID(text)
        except ValueError:
            warnings.append({"id": text, "reason": "invalid_uuid"})
            continue
        if text in valid:
            kept.append(text)
        else:
            warnings.append({"id": text, "reason": "not_in_open_graph"})
    return kept, warnings
